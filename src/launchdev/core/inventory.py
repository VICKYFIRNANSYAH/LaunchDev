"""Read-only view of everything Docker knows (containers, images, volumes) plus safe actions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .errors import ConfigError
from .manager import Runner, ServiceManager, parse_compose_ps
from .models import ServiceStatus

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,254}$")
CONTAINER_ACTIONS = ("start", "stop", "restart")


@dataclass(frozen=True)
class ContainerInfo:
    id: str
    name: str
    image: str
    state: str  # running, exited, created, paused, restarting ...
    status: str
    ports: str = ""
    project: str = ""  # compose project, if any

    @property
    def running(self) -> bool:
        return self.state == "running"


@dataclass(frozen=True)
class ImageInfo:
    id: str
    repository: str
    tag: str
    size: str
    created: str

    @property
    def name(self) -> str:
        return self.repository if self.tag in ("", "<none>") else f"{self.repository}:{self.tag}"


@dataclass(frozen=True)
class VolumeInfo:
    name: str
    driver: str


@dataclass
class Snapshot:
    """Everything the dashboard needs, collected in one background call."""

    statuses: list[ServiceStatus] = field(default_factory=list)
    containers: list[ContainerInfo] = field(default_factory=list)
    images: list[ImageInfo] = field(default_factory=list)


def _label(labels: str, key: str) -> str:
    for part in labels.split(","):
        k, _, v = part.partition("=")
        if k == key:
            return v
    return ""


class Inventory:
    def __init__(self, runner: Runner, action_timeout: float = 120.0) -> None:
        self.runner = runner
        self.action_timeout = action_timeout

    def containers(self) -> list[ContainerInfo]:
        out = self.runner.run(["ps", "-a", "--format", "{{json .}}"]).stdout
        rows = parse_compose_ps(out)
        result = [
            ContainerInfo(
                id=str(r.get("ID", "")),
                name=str(r.get("Names", "")),
                image=str(r.get("Image", "")),
                state=str(r.get("State", "")).lower(),
                status=str(r.get("Status", "")),
                ports=str(r.get("Ports", "")),
                project=_label(str(r.get("Labels", "")), "com.docker.compose.project"),
            )
            for r in rows
        ]
        return sorted(result, key=lambda c: (not c.running, c.name))

    def images(self) -> list[ImageInfo]:
        rows = parse_compose_ps(self.runner.run(["images", "--format", "{{json .}}"]).stdout)
        return [
            ImageInfo(
                id=str(r.get("ID", "")),
                repository=str(r.get("Repository", "")),
                tag=str(r.get("Tag", "")),
                size=str(r.get("Size", "")),
                created=str(r.get("CreatedSince", "")),
            )
            for r in rows
        ]

    def volumes(self) -> list[VolumeInfo]:
        rows = parse_compose_ps(self.runner.run(["volume", "ls", "--format", "{{json .}}"]).stdout)
        return sorted(
            (VolumeInfo(str(r.get("Name", "")), str(r.get("Driver", ""))) for r in rows),
            key=lambda v: v.name,
        )

    def version(self) -> str:
        return self.runner.run(["version", "--format", "{{.Server.Version}}"]).stdout.strip()

    def container_action(self, ident: str, action: str) -> None:
        """start / stop / restart a container. Deliberately no remove/prune."""
        if action not in CONTAINER_ACTIONS:
            raise ConfigError(f"Unsupported container action '{action}'")
        if not _ID_RE.match(ident):
            raise ConfigError(f"Invalid container id '{ident}'")
        self.runner.run([action, ident], timeout=self.action_timeout)

    def container_logs(self, ident: str, tail: int = 200) -> str:
        from .redact import redact

        if not _ID_RE.match(ident):
            raise ConfigError(f"Invalid container id '{ident}'")
        res = self.runner.run(["logs", "--tail", str(tail), ident])
        return redact((res.stdout + res.stderr).strip("\n"))


def take_snapshot(manager: ServiceManager, inventory: Inventory) -> Snapshot:
    return Snapshot(manager.status(), inventory.containers(), inventory.images())
