"""Run blocking functions off the GTK main loop and deliver results back on it."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, TypeVar

from gi.repository import GLib

T = TypeVar("T")


def run_async(
    func: Callable[[], T],
    on_done: Callable[[T | None, BaseException | None], Any],
) -> None:
    """Call ``func`` in a daemon thread; ``on_done(result, error)`` runs on the main loop."""

    def target() -> None:
        result: T | None = None
        error: BaseException | None = None
        try:
            result = func()
        except BaseException as exc:
            error = exc

        def deliver() -> bool:
            on_done(result, error)
            return GLib.SOURCE_REMOVE

        GLib.idle_add(deliver)

    threading.Thread(target=target, name="launchdev-worker", daemon=True).start()
