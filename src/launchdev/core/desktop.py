"""Launch desktop programs (terminal, editor). No GTK; usable from CLI and tests."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from .errors import LaunchDevError


class DesktopError(LaunchDevError):
    kind = "desktop"


def _terminal_argv(binary: str, command: Sequence[str], cwd: Path | None) -> list[str]:
    name = Path(binary).name
    cwd_s = str(cwd) if cwd else None
    if name == "gnome-terminal":
        argv = [binary]
        if cwd_s:
            argv.append(f"--working-directory={cwd_s}")
        return [*argv, "--", *command] if command else argv
    if name == "konsole":
        argv = [binary, *(["--workdir", cwd_s] if cwd_s else [])]
        return [*argv, "-e", *command] if command else argv
    if name == "xfce4-terminal":
        argv = [binary, *([f"--working-directory={cwd_s}"] if cwd_s else [])]
        return [*argv, "-x", *command] if command else argv
    # generic: x-terminal-emulator, alacritty, kitty, xterm ... (cwd set via Popen)
    return [binary, "-e", *command] if command else [binary]


def find_terminal() -> str | None:
    preferred = os.environ.get("TERMINAL")
    candidates = [preferred] if preferred else []
    candidates += [
        "gnome-terminal", "konsole", "xfce4-terminal", "x-terminal-emulator", "alacritty",
        "kitty", "xterm",
    ]  # fmt: skip
    for c in candidates:
        if c and (path := shutil.which(c)):
            return path
    return None


def open_terminal(command: Sequence[str] = (), cwd: Path | None = None) -> None:
    """Open a terminal window, optionally running ``command`` in ``cwd``."""
    terminal = find_terminal()
    if terminal is None:
        raise DesktopError(
            "No terminal emulator found.",
            hint="Install one (e.g. gnome-terminal) or set the TERMINAL environment variable.",
        )
    _spawn(_terminal_argv(terminal, command, cwd), cwd)


def open_editor(path: Path) -> None:
    editor = shutil.which("code") or shutil.which("codium")
    if editor is None:
        raise DesktopError(
            "VS Code ('code') was not found in PATH.", hint="Install VS Code or VSCodium."
        )
    _spawn([editor, str(path)], None)


def shell_join(argv: Sequence[str]) -> str:
    return " ".join(shlex.quote(a) for a in argv)


def _spawn(argv: list[str], cwd: Path | None) -> None:
    try:
        subprocess.Popen(
            argv,
            cwd=str(cwd) if cwd and cwd.is_dir() else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        raise DesktopError(f"Could not launch {argv[0]}: {exc}") from exc
