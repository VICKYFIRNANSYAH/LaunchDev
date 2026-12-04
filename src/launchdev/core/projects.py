"""Discover web projects in the projects folder (read-only, never enters excluded folders)."""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

_MARKERS: tuple[tuple[str, str], ...] = (
    ("artisan", "Laravel"),
    ("wp-config.php", "WordPress"),
    ("composer.json", "PHP · Composer"),
    ("package.json", "Node.js"),
    ("index.php", "PHP"),
    ("index.html", "Static site"),
    (".git", "Git repository"),
)
_SKIP = {"node_modules", "vendor", "__pycache__"}
MAX_PROJECTS = 500


@dataclass(frozen=True)
class Project:
    name: str
    path: Path
    rel: str  # path relative to the projects root, '/'-separated
    kind: str


def detect_kind(path: Path) -> str | None:
    for marker, kind in _MARKERS:
        if (path / marker).exists():
            return kind
    return None


def scan_projects(root: Path, exclude: Iterable[str] = (), max_depth: int = 2) -> list[Project]:
    """List projects under ``root``. A folder without markers is treated as a group and
    scanned one level deeper (up to ``max_depth``)."""
    excluded = set(exclude)
    found: list[Project] = []

    def walk(directory: Path, depth: int) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda e: e.name.lower())
        except OSError:
            return
        for entry in entries:
            if len(found) >= MAX_PROJECTS:
                return
            name = entry.name
            if name.startswith(".") or name in _SKIP or name in excluded:
                continue
            try:
                if not entry.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            path = Path(entry.path)
            kind = detect_kind(path)
            if kind:
                found.append(Project(name, path, path.relative_to(root).as_posix(), kind))
            elif depth < max_depth:
                walk(path, depth + 1)

    if root.is_dir():
        walk(root, 1)
    return sorted(found, key=lambda p: p.rel.lower())


def project_url(base_url: str, project: Project) -> str:
    return f"{base_url.rstrip('/')}/{quote(project.rel)}/"
