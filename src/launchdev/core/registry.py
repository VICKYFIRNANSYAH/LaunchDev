"""Declarative service definitions: one TOML file per service.

Built-in definitions ship in ``launchdev/services``. Users add or override services by
dropping a ``*.toml`` file in ``services_dir`` (default ``~/.config/launchdev/services.d``).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable
from importlib import resources
from pathlib import Path
from typing import Any

from .config import Config
from .errors import ConfigError, UnknownServiceError
from .models import HealthSpec, ServiceDef

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_KNOWN_KEYS = {
    "name", "title", "description", "compose_file", "compose_service", "ports", "url",
    "depends_on", "icon", "order", "health", "shell_command", "client_command", "client_label",
}  # fmt: skip
_HEALTH_KINDS = {"docker", "tcp", "http"}


def parse_definition(data: dict[str, Any], source: Path | None = None) -> ServiceDef:
    """Validate a decoded TOML table and build a :class:`ServiceDef`."""
    where = f" in {source}" if source else ""

    def fail(msg: str) -> ConfigError:
        return ConfigError(f"Invalid service definition{where}: {msg}")

    unknown = sorted(set(data) - _KNOWN_KEYS)
    if unknown:
        raise fail(f"unknown key(s): {', '.join(unknown)}")

    name = data.get("name")
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise fail("'name' is required: lowercase letters, digits, '-' or '_' (max 32 chars)")
    compose_file = data.get("compose_file")
    if not isinstance(compose_file, str) or not compose_file.strip():
        raise fail("'compose_file' is required")
    compose_service = data.get("compose_service", name)
    if not isinstance(compose_service, str) or not compose_service:
        raise fail("'compose_service' must be a string")

    ports = data.get("ports", [])
    if not isinstance(ports, list) or not all(
        isinstance(p, int) and not isinstance(p, bool) and 0 < p < 65536 for p in ports
    ):
        raise fail("'ports' must be a list of integers between 1 and 65535")

    url = data.get("url")
    if url is not None and (
        not isinstance(url, str) or not url.startswith(("http://", "https://"))
    ):
        raise fail("'url' must start with http:// or https://")

    depends_on = data.get("depends_on", [])
    if not isinstance(depends_on, list) or not all(isinstance(d, str) for d in depends_on):
        raise fail("'depends_on' must be a list of service names")

    order = data.get("order", 100)
    if not isinstance(order, int) or isinstance(order, bool):
        raise fail("'order' must be an integer")

    for key in ("title", "description", "icon", "shell_command", "client_command", "client_label"):
        if key in data and not isinstance(data[key], str):
            raise fail(f"'{key}' must be a string")

    health_raw = data.get("health", {})
    if not isinstance(health_raw, dict):
        raise fail("'health' must be a table")
    kind = health_raw.get("type", "docker")
    if kind not in _HEALTH_KINDS:
        raise fail(f"health.type must be one of {sorted(_HEALTH_KINDS)}")
    h_port = health_raw.get("port", ports[0] if ports else None)
    h_url = health_raw.get("url", url)
    h_timeout = health_raw.get("timeout", 2.0)
    if isinstance(h_timeout, bool) or not isinstance(h_timeout, int | float) or h_timeout <= 0:
        raise fail("health.timeout must be a positive number")
    if kind == "tcp" and h_port is None:
        raise fail("health.type 'tcp' needs a port (set 'ports' or health.port)")
    if kind == "http" and not h_url:
        raise fail("health.type 'http' needs a url (set 'url' or health.url)")

    return ServiceDef(
        name=name,
        compose_file=compose_file,
        compose_service=compose_service,
        title=data.get("title", ""),
        description=data.get("description", ""),
        ports=tuple(ports),
        url=url,
        depends_on=tuple(depends_on),
        icon=data.get("icon", "application-x-executable-symbolic"),
        order=order,
        shell_command=data.get("shell_command", ""),
        client_command=data.get("client_command", ""),
        client_label=data.get("client_label", "Open client"),
        health=HealthSpec(kind=kind, port=h_port, url=h_url, timeout=float(h_timeout)),
        source=source,
    )


def _load_dir(files: Iterable[Path]) -> tuple[list[ServiceDef], list[str]]:
    defs: list[ServiceDef] = []
    problems: list[str] = []
    for path in sorted(files):
        try:
            with path.open("rb") as fh:
                defs.append(parse_definition(tomllib.load(fh), path))
        except tomllib.TOMLDecodeError as exc:
            problems.append(f"Skipped {path}: invalid TOML ({exc})")
        except ConfigError as exc:
            problems.append(f"Skipped {path}: {exc.message}")
        except OSError as exc:
            problems.append(f"Skipped {path}: {exc}")
    return defs, problems


class ServiceRegistry:
    """Immutable-ish collection of service definitions, ordered by (order, name)."""

    def __init__(self, definitions: Iterable[ServiceDef], problems: Iterable[str] = ()) -> None:
        by_name: dict[str, ServiceDef] = {}
        for d in definitions:
            by_name[d.name] = d  # later definitions override earlier ones
        self._defs = dict(sorted(by_name.items(), key=lambda kv: (kv[1].order, kv[0])))
        #: Human-readable warnings about definition files that were skipped.
        self.problems: list[str] = list(problems)

    @classmethod
    def load(cls, config: Config) -> ServiceRegistry:
        builtin_dir = resources.files("launchdev") / "services"
        builtin_files = [Path(str(p)) for p in builtin_dir.iterdir() if p.name.endswith(".toml")]
        defs, problems = _load_dir(builtin_files)
        if config.services_dir.is_dir():
            user_defs, user_problems = _load_dir(config.services_dir.glob("*.toml"))
            defs += user_defs
            problems += user_problems
        return cls(defs, problems)

    def __iter__(self):
        return iter(self._defs.values())

    def __len__(self) -> int:
        return len(self._defs)

    def __contains__(self, name: object) -> bool:
        return name in self._defs

    @property
    def names(self) -> list[str]:
        return list(self._defs)

    def get(self, name: str) -> ServiceDef:
        try:
            return self._defs[name]
        except KeyError:
            raise UnknownServiceError(
                f"Unknown service '{name}'",
                hint=f"Available services: {', '.join(self._defs) or '(none)'}",
            ) from None

    def resolve(
        self, names: Iterable[str] | None = None, *, with_deps: bool = True
    ) -> list[ServiceDef]:
        """Return the requested services (all if ``None``) in dependency order.

        With ``with_deps`` the dependency closure is included, dependencies first.
        Raises :class:`ConfigError` on unknown dependencies or cycles.
        """
        wanted = list(self._defs) if names is None else list(dict.fromkeys(names))
        for n in wanted:
            self.get(n)
        result: list[str] = []
        visiting: list[str] = []

        def visit(name: str) -> None:
            if name in result:
                return
            if name in visiting:
                cycle = " -> ".join([*visiting[visiting.index(name) :], name])
                raise ConfigError(f"Dependency cycle between services: {cycle}")
            definition = self._defs.get(name)
            if definition is None:
                raise ConfigError(
                    f"Service '{visiting[-1] if visiting else name}' depends on unknown "
                    f"service '{name}'"
                )
            visiting.append(name)
            if with_deps:
                for dep in definition.depends_on:
                    visit(dep)
            visiting.pop()
            result.append(name)

        # Visit in registry order so that independent services keep a stable order.
        for name in sorted(wanted, key=lambda n: self._defs[n].order):
            visit(name)
        return [self._defs[n] for n in result]
