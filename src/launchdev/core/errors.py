"""Exception hierarchy. Every error carries a CLI exit code and an optional fix hint."""

from __future__ import annotations

# Exit codes used by the CLI (documented in README).
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2  # argparse
EXIT_NOT_RUNNING = 3  # `status`: at least one service is not running
EXIT_DOCKER = 10
EXIT_PERMISSION = 11
EXIT_PORT = 12
EXIT_CONFIG = 13
EXIT_TIMEOUT = 14


class LaunchDevError(Exception):
    """Base class for all expected, user-facing errors."""

    exit_code = EXIT_ERROR
    kind = "error"

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def to_dict(self) -> dict[str, str | None]:
        return {"type": self.kind, "message": self.message, "hint": self.hint}


class ConfigError(LaunchDevError):
    exit_code = EXIT_CONFIG
    kind = "config"


class UnknownServiceError(ConfigError):
    kind = "unknown_service"


class DockerNotFoundError(LaunchDevError):
    exit_code = EXIT_DOCKER
    kind = "docker_not_found"


class DockerDaemonError(LaunchDevError):
    exit_code = EXIT_DOCKER
    kind = "docker_daemon"


class DockerPermissionError(LaunchDevError):
    exit_code = EXIT_PERMISSION
    kind = "docker_permission"


class PortConflictError(LaunchDevError):
    exit_code = EXIT_PORT
    kind = "port_conflict"

    def __init__(self, message: str, hint: str | None = None, port: int | None = None) -> None:
        super().__init__(message, hint)
        self.port = port


class CommandTimeoutError(LaunchDevError):
    exit_code = EXIT_TIMEOUT
    kind = "timeout"


class CommandFailedError(LaunchDevError):
    kind = "command_failed"
