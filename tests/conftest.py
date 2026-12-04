from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from launchdev.core import Config, ServiceManager, ServiceRegistry
from launchdev.core.docker import CommandResult
from launchdev.core.errors import LaunchDevError
from launchdev.core.registry import parse_definition


class FakeDocker:
    """Scriptable stand-in for DockerRunner that simulates compose state in memory."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        #: compose file -> service -> dict(State=..., Health=...)
        self.rows: dict[str, dict[str, dict[str, str]]] = {}
        self.fail_with: LaunchDevError | None = None
        self.on_up: dict[str, str] = {"State": "running", "Health": "healthy"}
        self.log_text = "line one\n"

    def set(self, file: Path, service: str, state: str, health: str = "") -> None:
        self.rows.setdefault(str(file), {})[service] = {"State": state, "Health": health}

    def run(self, args: Sequence[str], timeout: float | None = None) -> CommandResult:
        args = list(args)
        self.calls.append(args)
        if self.fail_with is not None:
            raise self.fail_with
        file = args[args.index("-f") + 1]
        verb = args[3]
        if verb == "ps":
            rows = [
                {"Service": svc, "Name": f"x-{svc}-1", "ExitCode": 0, "Status": row["State"], **row}
                for svc, row in self.rows.get(file, {}).items()
            ]
            return CommandResult(tuple(args), 0, "\n".join(json.dumps(r) for r in rows), "")
        if verb == "up":
            for svc in args[args.index("-d") + 1 :]:
                self.rows.setdefault(file, {})[svc] = dict(self.on_up)
        elif verb == "stop":
            for svc in args[4:]:
                if svc in self.rows.get(file, {}):
                    self.rows[file][svc] = {"State": "exited", "Health": ""}
        elif verb == "logs":
            return CommandResult(tuple(args), 0, self.log_text, "")
        return CommandResult(tuple(args), 0, "", "")

    def stream(self, args: Sequence[str]) -> Iterator[str]:
        self.calls.append(list(args))
        yield from self.log_text.splitlines()


@pytest.fixture
def stacks(tmp_path: Path) -> Path:
    for sub in ("db", "web"):
        (tmp_path / sub).mkdir()
        (tmp_path / sub / "compose.yaml").write_text("services: {}\n")
    return tmp_path


@pytest.fixture
def registry() -> ServiceRegistry:
    def d(**kw):
        return parse_definition(kw)

    return ServiceRegistry(
        [
            d(name="web", compose_file="web/compose.yaml", ports=[8081], order=30),
            d(name="mysql", compose_file="db/compose.yaml", ports=[3306], order=10),
            d(
                name="pma",
                compose_file="db/compose.yaml",
                compose_service="phpmyadmin",
                ports=[8080],
                depends_on=["mysql"],
                order=20,
            ),
        ]
    )


@pytest.fixture
def fake() -> FakeDocker:
    return FakeDocker()


@pytest.fixture
def manager(
    stacks: Path, registry: ServiceRegistry, fake: FakeDocker, monkeypatch
) -> ServiceManager:
    # never touch real sockets in unit tests
    monkeypatch.setattr("launchdev.core.probe.port_in_use", lambda *a, **k: False)
    monkeypatch.setattr("launchdev.core.probe.http_responds", lambda *a, **k: True)
    cfg = Config(stacks_dir=stacks, wait_timeout=3.0)
    return ServiceManager(cfg, registry, fake, sleep=lambda _s: None)
