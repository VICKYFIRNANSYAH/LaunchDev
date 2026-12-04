"""Tiny persistent UI state (window size, theme) in ~/.config/launchdev/state.json."""

from __future__ import annotations

import json
from typing import Any

from launchdev.core.config import config_dir


def load_state() -> dict[str, Any]:
    try:
        data = json.loads((config_dir() / "state.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(**updates: Any) -> None:
    try:
        state = load_state()
        state.update(updates)
        config_dir().mkdir(parents=True, exist_ok=True)
        (config_dir() / "state.json").write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass
