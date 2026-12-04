"""Plain data types shared by the core, CLI and GUI."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

BIND_HOST = "127.0.0.1"


class State(StrEnum):
    RUNNING = "running"
    STOPPED = "stopped"
    STARTING = "starting"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"

    @property
    def is_active(self) -> bool:
        """True when the container is up in some form (so *Stop* makes sense)."""
        return self in (State.RUNNING, State.STARTING, State.UNHEALTHY)


@dataclass(frozen=True)
class HealthSpec:
    """Extra readiness probe used when Docker itself reports no healthcheck.

    ``kind`` is ``docker`` (trust Docker, the default), ``tcp`` or ``http``.
    """

    kind: str = "docker"
    port: int | None = None
    url: str | None = None
    timeout: float = 2.0


@dataclass(frozen=True)
class ServiceDef:
    name: str
    compose_file: str
    compose_service: str
    title: str = ""
    description: str = ""
    ports: tuple[int, ...] = ()
    url: str | None = None
    depends_on: tuple[str, ...] = ()
    icon: str = "application-x-executable-symbolic"
    order: int = 100
    #: Command run inside the container for "Open shell" (default: bash, else sh).
    shell_command: str = ""
    #: Optional client command, e.g. a database CLI. Runs inside the container, so
    #: ``$ENV`` variables defined by the compose service expand there (no secrets pass through us).
    client_command: str = ""
    client_label: str = "Open client"
    health: HealthSpec = field(default_factory=HealthSpec)
    source: Path | None = None

    @property
    def display_name(self) -> str:
        return self.title or self.name


@dataclass(frozen=True)
class ServiceStatus:
    name: str
    state: State
    detail: str = ""
    container: str | None = None
    exit_code: int | None = None

    def to_dict(self, definition: ServiceDef | None = None) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "state": self.state.value,
            "detail": self.detail,
            "container": self.container,
            "exit_code": self.exit_code,
        }
        if definition is not None:
            data.update(
                title=definition.display_name,
                ports=list(definition.ports),
                url=definition.url,
            )
        return data
