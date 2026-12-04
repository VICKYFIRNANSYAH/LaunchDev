"""Thin, safe wrapper around the ``docker`` CLI (subprocess with timeouts, error mapping)."""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from .errors import (
    CommandFailedError,
    CommandTimeoutError,
    DockerDaemonError,
    DockerNotFoundError,
    DockerPermissionError,
    LaunchDevError,
    PortConflictError,
)
from .redact import redact

_PORT_RE = re.compile(
    r"(?:Bind for|listen tcp4?|listen tcp6?)\s+(?:[\d.:\[\]a-f]*:)?(\d{2,5})", re.I
)


@dataclass(frozen=True)
class CommandResult:
    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


def classify_failure(stderr: str, args: Sequence[str] = ()) -> LaunchDevError:
    """Map docker's stderr to a specific, actionable error."""
    text = redact(stderr.strip())
    low = text.lower()
    if "cannot connect to the docker daemon" in low or "is the docker daemon running" in low:
        return DockerDaemonError(
            "The Docker daemon is not running.",
            hint="Start it with: sudo systemctl start docker",
        )
    if "permission denied" in low and ("docker.sock" in low or "docker daemon" in low):
        return DockerPermissionError(
            "Permission denied while talking to Docker.",
            hint="Add yourself to the docker group and log in again (usermod -aG docker $USER).",
        )
    if "port is already allocated" in low or "address already in use" in low:
        match = _PORT_RE.search(text)
        port = int(match.group(1)) if match else None
        label = f"Port {port}" if port else "A required port"
        return PortConflictError(
            f"{label} is already in use by another process.",
            hint="Stop whatever uses the port, or change the port mapping in the compose file.",
            port=port,
        )
    first = next((ln for ln in text.splitlines() if ln.strip()), "docker command failed")
    cmd = " ".join(a for a in args[:4])
    return CommandFailedError(f"docker {cmd}: {first}".strip(), hint=_tail(text))


def _tail(text: str, lines: int = 8) -> str | None:
    rows = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join(rows[-lines:]) or None


class DockerRunner:
    """Runs ``docker <args>`` and raises :class:`LaunchDevError` subclasses on failure."""

    def __init__(self, docker_bin: str = "docker", default_timeout: float = 30.0) -> None:
        self.docker_bin = docker_bin
        self.default_timeout = default_timeout

    def _binary(self) -> str:
        path = shutil.which(self.docker_bin)
        if path is None:
            raise DockerNotFoundError(
                f"'{self.docker_bin}' was not found in PATH.",
                hint="Install Docker Engine and the compose plugin: https://docs.docker.com/engine/install/ubuntu/",
            )
        return path

    def run(self, args: Sequence[str], timeout: float | None = None) -> CommandResult:
        argv = [self._binary(), *args]
        limit = timeout if timeout is not None else self.default_timeout
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=limit,
                stdin=subprocess.DEVNULL,
                errors="replace",
            )
        except FileNotFoundError as exc:
            raise DockerNotFoundError(f"Cannot execute '{self.docker_bin}': {exc}") from exc
        except PermissionError as exc:
            raise DockerPermissionError(f"Cannot execute '{self.docker_bin}': {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise CommandTimeoutError(
                f"'docker {' '.join(args[:4])}' did not finish within {limit:.0f}s.",
                hint="Check `docker ps`; the daemon may be overloaded or still pulling images.",
            ) from exc
        if proc.returncode != 0:
            raise classify_failure(proc.stderr or proc.stdout, args)
        return CommandResult(tuple(args), proc.returncode, proc.stdout, proc.stderr)

    def stream(self, args: Sequence[str]) -> Iterator[str]:
        """Yield redacted output lines of a long-running command (``logs -f``)."""
        argv = [self._binary(), *args]
        try:
            proc = subprocess.Popen(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                errors="replace",
            )
        except OSError as exc:
            raise DockerNotFoundError(f"Cannot execute '{self.docker_bin}': {exc}") from exc
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                yield redact(line.rstrip("\n"))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
