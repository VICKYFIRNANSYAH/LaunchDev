"""High level operations: status / start / stop / restart / logs."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path
from typing import Any, Protocol

from . import probe
from .config import Config
from .docker import CommandResult, DockerRunner
from .errors import ConfigError, PortConflictError
from .models import BIND_HOST, ServiceDef, ServiceStatus, State
from .redact import redact
from .registry import ServiceRegistry

Progress = Callable[[str], None]


class Runner(Protocol):
    def run(self, args: Sequence[str], timeout: float | None = None) -> CommandResult: ...

    def stream(self, args: Sequence[str]) -> Iterator[str]: ...


def parse_compose_ps(output: str) -> list[dict[str, Any]]:
    """Parse ``docker compose ps --format json`` (NDJSON or a single JSON array)."""
    text = output.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
        return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else [data]
    except json.JSONDecodeError:
        rows = []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return rows


def _state_from_row(row: dict[str, Any]) -> State:
    state = str(row.get("State", "")).lower()
    health = str(row.get("Health", "")).lower()
    if state == "running":
        if health == "unhealthy":
            return State.UNHEALTHY
        if health == "starting":
            return State.STARTING
        return State.RUNNING
    if state in ("created", "restarting"):
        return State.STARTING
    # exited, dead, paused, removing, ...
    return State.STOPPED


class ServiceManager:
    def __init__(
        self,
        config: Config | None = None,
        registry: ServiceRegistry | None = None,
        runner: Runner | None = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config or Config()
        self.registry = registry if registry is not None else ServiceRegistry.load(self.config)
        self.runner: Runner = runner or DockerRunner(
            self.config.docker_bin, self.config.query_timeout
        )
        self._sleep = sleep
        self._clock = clock
        # Serialises start/stop so two clicks / two processes of this app never interleave.
        self._op_lock = threading.RLock()

    # ------------------------------------------------------------------ helpers
    def compose_path(self, definition: ServiceDef) -> Path:
        path = Path(definition.compose_file).expanduser()
        return path if path.is_absolute() else self.config.stacks_dir / path

    def _compose(self, definition: ServiceDef, *rest: str) -> list[str]:
        return ["compose", "-f", str(self.compose_path(definition)), *rest]

    def _require_compose_files(self, defs: Sequence[ServiceDef]) -> None:
        for d in defs:
            path = self.compose_path(d)
            if not path.is_file():
                raise ConfigError(
                    f"Compose file for '{d.name}' not found: {path}",
                    hint="Set `stacks_dir` in ~/.config/launchdev/config.toml or fix compose_file.",
                )

    def _batches(self, defs: Sequence[ServiceDef]) -> list[tuple[str, list[ServiceDef]]]:
        """Group consecutive services that share a compose file (keeps dependency order)."""
        return [
            (key, list(items))
            for key, items in groupby(defs, key=lambda d: str(self.compose_path(d)))
        ]

    # ------------------------------------------------------------------- status
    def status(self, names: Sequence[str] | None = None) -> list[ServiceStatus]:
        """Current status of the given services (all by default), in registry order."""
        defs = self.registry.resolve(names, with_deps=False)
        # resolve() orders by dependency; present in registry order instead
        defs = sorted(defs, key=lambda d: (d.order, d.name))
        files = list(dict.fromkeys(str(self.compose_path(d)) for d in defs))
        rows_by_file: dict[str, dict[str, dict[str, Any]] | None] = {}

        def fetch(file: str) -> tuple[str, dict[str, dict[str, Any]] | None]:
            if not Path(file).is_file():
                return file, None
            result = self.runner.run(["compose", "-f", file, "ps", "-a", "--format", "json"])
            by_service: dict[str, dict[str, Any]] = {}
            for row in parse_compose_ps(result.stdout):
                svc = row.get("Service")
                if isinstance(svc, str):
                    by_service[svc] = row
            return file, by_service

        if len(files) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(files))) as pool:
                for file, rows in pool.map(fetch, files):
                    rows_by_file[file] = rows
        else:
            for file in files:
                rows_by_file[file] = fetch(file)[1]

        return [self._build_status(d, rows_by_file[str(self.compose_path(d))]) for d in defs]

    def _build_status(self, d: ServiceDef, rows: dict[str, dict[str, Any]] | None) -> ServiceStatus:
        if rows is None:
            return ServiceStatus(
                d.name, State.UNKNOWN, f"compose file missing: {self.compose_path(d)}"
            )
        row = rows.get(d.compose_service)
        if row is None:
            return ServiceStatus(d.name, State.STOPPED, "not created")
        state = _state_from_row(row)
        exit_code = row.get("ExitCode")
        detail = redact(str(row.get("Status", "")))
        no_docker_health = not str(row.get("Health", ""))
        if (
            state is State.RUNNING
            and no_docker_health
            and d.health.kind != "docker"
            and not self._probe_ok(d)
        ):
            state = State.STARTING
            detail = f"{detail} (waiting for {d.health.kind} probe)".strip()
        return ServiceStatus(
            d.name,
            state,
            detail,
            container=row.get("Name") or None,
            exit_code=exit_code if isinstance(exit_code, int) else None,
        )

    def _probe_ok(self, d: ServiceDef) -> bool:
        h = d.health
        if h.kind == "tcp" and h.port:
            return probe.port_in_use(h.port, BIND_HOST, h.timeout)
        if h.kind == "http" and h.url:
            return probe.http_responds(h.url, h.timeout)
        return True

    # -------------------------------------------------------------------- start
    def start(
        self,
        names: Sequence[str] | None = None,
        *,
        wait: bool = True,
        progress: Progress | None = None,
    ) -> list[ServiceStatus]:
        """Start services (and their dependencies). Returns the final statuses.

        With ``wait`` the call polls until nothing is in the *starting* state any more
        or ``wait_timeout`` elapsed.
        """
        say = progress or (lambda _msg: None)
        targets = self.registry.resolve(names)
        with self._op_lock:
            self._require_compose_files(targets)
            current = {s.name: s for s in self.status([d.name for d in targets])}
            pending = [d for d in targets if current[d.name].state is not State.RUNNING]
            for d in pending:
                if current[d.name].state is State.STOPPED:
                    self._check_ports_free(d)
            for file, batch in self._batches(pending):
                labels = ", ".join(d.name for d in batch)
                say(f"Starting {labels}…")
                self.runner.run(
                    ["compose", "-f", file, "up", "-d", *(d.compose_service for d in batch)],
                    timeout=self.config.start_timeout,
                )
            if not pending:
                say("Everything is already running.")
            final = (
                self._wait_settled(targets)
                if wait and pending
                else self.status([d.name for d in targets])
            )
            for s in final:
                say(f"{s.name}: {s.state.value}")
            return final

    def _check_ports_free(self, d: ServiceDef) -> None:
        for port in d.ports:
            if probe.port_in_use(port):
                raise PortConflictError(
                    f"Cannot start '{d.name}': port {port} on {BIND_HOST} is already in use.",
                    hint=f"Find the owner with: ss -ltnp 'sport = :{port}'",
                    port=port,
                )

    def _wait_settled(self, targets: Sequence[ServiceDef]) -> list[ServiceStatus]:
        names = [d.name for d in targets]
        deadline = self._clock() + self.config.wait_timeout
        while True:
            statuses = self.status(names)
            if all(s.state is not State.STARTING for s in statuses) or self._clock() >= deadline:
                return statuses
            self._sleep(1.0)

    # --------------------------------------------------------------------- stop
    def stop(
        self, names: Sequence[str] | None = None, *, progress: Progress | None = None
    ) -> list[ServiceStatus]:
        """Stop services (containers are kept, like ``docker compose stop``)."""
        say = progress or (lambda _msg: None)
        targets = list(reversed(self.registry.resolve(names, with_deps=False)))
        with self._op_lock:
            current = {s.name: s for s in self.status([d.name for d in targets])}
            active = [d for d in targets if current[d.name].state.is_active]
            self._require_compose_files(active)
            for file, batch in self._batches(active):
                say(f"Stopping {', '.join(d.name for d in batch)}…")
                self.runner.run(
                    ["compose", "-f", file, "stop", *(d.compose_service for d in batch)],
                    timeout=self.config.stop_timeout,
                )
            if not active:
                say("Everything is already stopped.")
            final = self.status([d.name for d in targets])
            for s in final:
                say(f"{s.name}: {s.state.value}")
            return final

    def restart(
        self,
        names: Sequence[str] | None = None,
        *,
        wait: bool = True,
        progress: Progress | None = None,
    ) -> list[ServiceStatus]:
        with self._op_lock:
            self.stop(names, progress=progress)
            return self.start(names, wait=wait, progress=progress)

    # -------------------------------------------------------------------- exec
    def exec_command(self, name: str, *, client: bool = False) -> list[str]:
        """argv for an interactive shell (or the service's client) inside a container.

        Meant to be run in a terminal. Nothing secret is placed on the command line.
        """
        d = self.registry.get(name)
        self._require_compose_files([d])
        if client:
            if not d.client_command:
                raise ConfigError(f"Service '{name}' defines no client_command")
            inner = d.client_command
        else:
            inner = d.shell_command or "command -v bash >/dev/null 2>&1 && exec bash || exec sh"
        return [
            self.config.docker_bin,
            *self._compose(d, "exec", d.compose_service, "sh", "-c", inner),
        ]

    # --------------------------------------------------------------------- logs
    def _log_args(
        self, file: str, defs: Sequence[ServiceDef], tail: int, follow: bool
    ) -> list[str]:
        args = ["compose", "-f", file, "logs", "--no-color", "--tail", str(tail)]
        if follow:
            args.append("--follow")
        return [*args, *(d.compose_service for d in defs)]

    def logs(self, name: str | None = None, tail: int = 100) -> str:
        """Recent log lines of one service (or all), with secrets redacted."""
        defs = self.registry.resolve([name] if name else None, with_deps=False)
        self._require_compose_files(defs)
        chunks: list[str] = []
        for file, batch in self._batches(defs):
            result = self.runner.run(self._log_args(file, batch, tail, False))
            chunks.append(result.stdout + result.stderr)
        return redact("".join(chunks).strip("\n"))

    def stream_logs(self, name: str, tail: int = 100) -> Iterator[str]:
        """Follow the logs of one service (blocking generator, redacted lines)."""
        definition = self.registry.get(name)
        self._require_compose_files([definition])
        file = str(self.compose_path(definition))
        yield from self.runner.stream(self._log_args(file, [definition], tail, True))
