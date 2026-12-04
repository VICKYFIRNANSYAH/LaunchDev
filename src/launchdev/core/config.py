"""User configuration (``~/.config/launchdev/config.toml``)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ConfigError


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "launchdev"


def default_config_path() -> Path:
    override = os.environ.get("LAUNCHDEV_CONFIG")
    return Path(override).expanduser() if override else config_dir() / "config.toml"


@dataclass(frozen=True)
class Config:
    """Runtime settings. All values have safe defaults; the file is optional."""

    #: Relative ``compose_file`` paths in service definitions resolve against this.
    stacks_dir: Path = Path("/opt/stacks")
    #: Extra directory with user service definitions (``*.toml``). Overrides built-ins by name.
    services_dir: Path = field(default_factory=lambda: config_dir() / "services.d")
    docker_bin: str = "docker"
    #: Folder scanned by the Projects page (also the web server's document root).
    projects_dir: Path = field(default_factory=lambda: Path.home() / "Projects")
    #: Folder names the Projects page never lists or enters.
    projects_exclude: tuple[str, ...] = ()
    #: Seconds allowed for quick docker calls (``ps``, ``logs``).
    query_timeout: float = 30.0
    #: Seconds allowed for ``compose up -d`` (image pulls can be slow).
    start_timeout: float = 300.0
    #: Seconds allowed for ``compose stop``.
    stop_timeout: float = 120.0
    #: After ``start``, how long to wait for services to leave the "starting" state.
    wait_timeout: float = 90.0
    #: GUI status refresh interval (seconds).
    poll_interval: int = 3
    source: Path | None = None


_PATH_KEYS = {"stacks_dir", "services_dir", "projects_dir"}
_FLOAT_KEYS = {"query_timeout", "start_timeout", "stop_timeout", "wait_timeout"}
_KNOWN = _PATH_KEYS | _FLOAT_KEYS | {"docker_bin", "poll_interval", "projects_exclude"}


def load_config(path: Path | str | None = None) -> Config:
    """Load the config file; a missing file yields the defaults."""
    cfg_path = Path(path).expanduser() if path else default_config_path()
    if not cfg_path.is_file():
        return Config()
    try:
        with cfg_path.open("rb") as fh:
            data: dict[str, Any] = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"Cannot read config {cfg_path}: {exc}") from exc

    unknown = sorted(set(data) - _KNOWN)
    if unknown:
        raise ConfigError(
            f"Unknown key(s) in {cfg_path}: {', '.join(unknown)}",
            hint=f"Valid keys: {', '.join(sorted(_KNOWN))}",
        )

    values: dict[str, Any] = {"source": cfg_path}
    for key, raw in data.items():
        if key in _PATH_KEYS:
            if not isinstance(raw, str) or not raw:
                raise ConfigError(f"'{key}' in {cfg_path} must be a non-empty string")
            values[key] = Path(os.path.expandvars(raw)).expanduser()
        elif key in _FLOAT_KEYS:
            if isinstance(raw, bool) or not isinstance(raw, int | float) or raw <= 0:
                raise ConfigError(f"'{key}' in {cfg_path} must be a positive number")
            values[key] = float(raw)
        elif key == "poll_interval":
            if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
                raise ConfigError(f"'poll_interval' in {cfg_path} must be an integer >= 1")
            values[key] = raw
        elif key == "projects_exclude":
            if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
                raise ConfigError(f"'projects_exclude' in {cfg_path} must be a list of strings")
            values[key] = tuple(raw)
        elif key == "docker_bin":
            if not isinstance(raw, str) or not raw:
                raise ConfigError(f"'docker_bin' in {cfg_path} must be a non-empty string")
            values[key] = raw
    return Config(**values)
