"""Command line interface: ``launchdev start|stop|restart|status|logs|list|gui``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from typing import Any

from . import __version__
from .core import (
    LaunchDevError,
    ServiceManager,
    ServiceStatus,
    State,
    load_config,
)
from .core.errors import EXIT_ERROR, EXIT_NOT_RUNNING, EXIT_OK, EXIT_USAGE

_COLORS = {
    State.RUNNING: "32",
    State.STARTING: "33",
    State.UNHEALTHY: "31",
    State.STOPPED: "90",
    State.UNKNOWN: "35",
}


def _use_color() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="machine-readable JSON output",
    )
    common.add_argument(
        "--config",
        metavar="FILE",
        default=argparse.SUPPRESS,
        help="config file (default: ~/.config/launchdev/config.toml)",
    )

    parser = argparse.ArgumentParser(
        prog="launchdev",
        description="Start, stop and inspect your local dev stack (MySQL, PHP web, phpMyAdmin).",
        parents=[common],
    )
    parser.add_argument("--version", action="version", version=f"launchdev {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    def add(name: str, help_: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_, description=help_, parents=[common])

    for name, text in (("start", "start services"), ("restart", "restart services")):
        p = add(name, text)
        p.add_argument("services", nargs="*", metavar="SERVICE", help="default: all")
        p.add_argument(
            "--no-wait", action="store_true", help="do not wait until services are healthy"
        )
    p = add("stop", "stop services")
    p.add_argument("services", nargs="*", metavar="SERVICE", help="default: all")
    p = add("status", "show service status (exit code 3 if any service is not running)")
    p.add_argument("services", nargs="*", metavar="SERVICE", help="default: all")
    p = add("logs", "show service logs")
    p.add_argument("service", nargs="?", metavar="SERVICE", help="default: all")
    p.add_argument("-n", "--tail", type=int, default=100, metavar="N", help="lines (default 100)")
    p.add_argument("-f", "--follow", action="store_true", help="follow output (needs SERVICE)")
    add("list", "list available service definitions")
    add("gui", "open the graphical interface")
    return parser


def _fmt_state(state: State, color: bool) -> str:
    text = state.value.ljust(9)
    return f"\033[{_COLORS[state]}m{text}\033[0m" if color else text


def _print_table(statuses: Sequence[ServiceStatus], manager: ServiceManager) -> None:
    color = _use_color()
    name_w = max((len(s.name) for s in statuses), default=4)
    for s in statuses:
        d = manager.registry.get(s.name)
        ports = ",".join(str(p) for p in d.ports) or "-"
        extra = d.url or ""
        print(f"{s.name.ljust(name_w)}  {_fmt_state(s.state, color)}  {ports.ljust(6)}  {extra}")
        if s.state is State.UNKNOWN and s.detail:
            print(f"{' ' * name_w}  ! {s.detail}")


def _report(
    action: str, statuses: Sequence[ServiceStatus], manager: ServiceManager, as_json: bool
) -> int:
    expected_up = action in ("start", "restart", "status")
    if action == "stop":
        ok = all(s.state is State.STOPPED for s in statuses)
    else:
        ok = all(s.state is State.RUNNING for s in statuses) if expected_up else True
    if as_json:
        _emit_json(
            {
                "action": action,
                "ok": ok,
                "services": [s.to_dict(manager.registry.get(s.name)) for s in statuses],
            }
        )
    else:
        _print_table(statuses, manager)
    if ok:
        return EXIT_OK
    return EXIT_NOT_RUNNING if action == "status" else EXIT_ERROR


def run(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    as_json: bool = getattr(args, "json", False)
    if args.command is None:
        parser.print_help()
        return EXIT_USAGE
    if args.command == "gui":
        from .gui.app import main as gui_main

        return gui_main([sys.argv[0]])

    try:
        config = load_config(getattr(args, "config", None))
        manager = ServiceManager(config)
        for problem in manager.registry.problems:
            print(f"warning: {problem}", file=sys.stderr)
        names = getattr(args, "services", None) or None

        if args.command == "list":
            rows = [
                {
                    "name": d.name,
                    "title": d.display_name,
                    "ports": list(d.ports),
                    "url": d.url,
                    "compose_file": str(manager.compose_path(d)),
                    "depends_on": list(d.depends_on),
                }
                for d in manager.registry
            ]
            if as_json:
                _emit_json({"services": rows})
            else:
                for r in rows:
                    print(f"{r['name']:<12} {r['title']:<24} {r['compose_file']}")
            return EXIT_OK

        progress = None if as_json else (lambda msg: print(msg, flush=True))
        if args.command == "status":
            return _report("status", manager.status(names), manager, as_json)
        if args.command == "start":
            return _report(
                "start",
                manager.start(names, wait=not args.no_wait, progress=progress),
                manager,
                as_json,
            )
        if args.command == "restart":
            return _report(
                "restart",
                manager.restart(names, wait=not args.no_wait, progress=progress),
                manager,
                as_json,
            )
        if args.command == "stop":
            return _report("stop", manager.stop(names, progress=progress), manager, as_json)
        if args.command == "logs":
            if args.tail < 0:
                parser.error("--tail must be >= 0")
            if args.follow:
                if as_json:
                    parser.error("--follow cannot be combined with --json")
                if not args.service:
                    parser.error("--follow needs a SERVICE name")
                try:
                    for line in manager.stream_logs(args.service, args.tail):
                        print(line, flush=True)
                except KeyboardInterrupt:
                    pass
                return EXIT_OK
            text = manager.logs(args.service, args.tail)
            if as_json:
                _emit_json({"service": args.service, "logs": text})
            elif text:
                print(text)
            return EXIT_OK
    except LaunchDevError as exc:
        if as_json:
            _emit_json({"ok": False, "error": exc.to_dict()})
        else:
            print(f"error: {exc.message}", file=sys.stderr)
            if exc.hint:
                print(f"hint: {exc.hint}", file=sys.stderr)
        return exc.exit_code
    parser.error(f"unhandled command {args.command}")  # pragma: no cover
    return EXIT_USAGE  # pragma: no cover


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(argv)
    except BrokenPipeError:  # e.g. `launchdev logs | head`
        return EXIT_OK
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
