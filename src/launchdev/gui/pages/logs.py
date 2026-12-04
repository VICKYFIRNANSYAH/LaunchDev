"""Logs page: activity log, service logs and any container's logs, with filter and follow."""

from __future__ import annotations

from datetime import datetime

from gi.repository import Gtk

from launchdev.core.inventory import Snapshot

from ..widgets import icon_button
from ..worker import run_async
from .base import Page, search_entry

ACTIVITY = "activity"


class LogsPage(Page):
    page_id = "logs"
    title = "Logs"
    icon = "text-x-generic-symbolic"

    def __init__(self, win) -> None:
        super().__init__(win)
        self._sources: list[tuple[str, str]] = [(ACTIVITY, "Activity")]
        self._texts: dict[str, str] = {ACTIVITY: ""}
        self._building = False

        bar = Gtk.Box(spacing=8, margin_start=16, margin_end=16, margin_top=12, margin_bottom=8)
        self.dropdown = Gtk.DropDown.new_from_strings([lbl for _k, lbl in self._sources])
        self.dropdown.connect("notify::selected", self._on_source_changed)
        bar.append(self.dropdown)
        self.filter = search_entry("Filter lines")
        self.filter.connect("search-changed", lambda _e: self._render())
        bar.append(self.filter)
        self.follow = Gtk.ToggleButton(icon_name="media-playlist-repeat-symbolic", active=True)
        self.follow.set_tooltip_text("Follow: reload and scroll to the newest line")
        bar.append(self.follow)
        copy = icon_button("edit-copy-symbolic", "Copy visible log")
        copy.connect("clicked", self._copy)
        bar.append(copy)
        clear = icon_button("edit-clear-all-symbolic", "Clear activity log")
        clear.connect("clicked", self._clear)
        bar.append(clear)
        self.append(bar)

        self.view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.add_css_class("log-view-page")
        sw = Gtk.ScrolledWindow(vexpand=True)
        sw.set_child(self.view)
        self.append(sw)

    # -- sources -----------------------------------------------------------
    @property
    def source_key(self) -> str:
        return self._sources[self.dropdown.get_selected()][0]

    def _rebuild_sources(self) -> None:
        sources = [(ACTIVITY, "Activity")]
        names = set()
        for d in self.win.manager.registry:
            sources.append((f"service:{d.name}", f"{d.display_name}"))
            names.add(d.name)
        snap = self.win.snapshot
        known_containers = {
            s.container for s in (snap.statuses if snap else []) if getattr(s, "container", None)
        }
        for c in snap.containers if snap else []:
            if c.name not in known_containers:
                sources.append((f"container:{c.name}", f"Container · {c.name}"))
        if sources == self._sources:
            return
        current = self.source_key
        self._sources = sources
        self._building = True
        self.dropdown.set_model(Gtk.StringList.new([lbl for _k, lbl in sources]))
        keys = [k for k, _l in sources]
        self.dropdown.set_selected(keys.index(current) if current in keys else 0)
        self._building = False

    def select(self, key: str) -> None:
        self._rebuild_sources()
        if key.startswith("container:") and key not in [k for k, _ in self._sources]:
            self._sources.append((key, f"Container · {key.split(':', 1)[1]}"))
            self._building = True
            self.dropdown.set_model(Gtk.StringList.new([lbl for _k, lbl in self._sources]))
            self._building = False
        keys = [k for k, _l in self._sources]
        if key in keys:
            self.dropdown.set_selected(keys.index(key))
        self.reload()

    # -- content ---------------------------------------------------------------
    def log_activity(self, message: str) -> None:
        self._texts[ACTIVITY] += f"[{datetime.now():%H:%M:%S}] {message}\n"
        if self.source_key == ACTIVITY:
            self._render()

    def on_shown(self) -> None:
        self._rebuild_sources()
        self.reload()

    def refresh(self, snapshot: Snapshot | None) -> None:
        self._rebuild_sources()
        if self.follow.get_active():
            self.reload()

    def _on_source_changed(self, *_a: object) -> None:
        if not self._building:
            self._render()
            self.reload()

    def reload(self) -> None:
        key = self.source_key
        if key == ACTIVITY:
            self._render()
            return
        kind, _, name = key.partition(":")

        def fetch() -> str:
            if kind == "service":
                return self.win.manager.logs(name, tail=300)
            return self.win.inventory.container_logs(name, tail=300)

        def done(text, error) -> None:
            if error is not None:
                msg = getattr(error, "message", str(error))
                self._texts[key] = f"Could not read logs: {msg}"
            else:
                self._texts[key] = text or "(no log output yet)"
            if self.source_key == key:
                self._render()

        run_async(fetch, done)

    def _visible_text(self) -> str:
        text = self._texts.get(self.source_key, "")
        needle = self.filter.get_text().strip().lower()
        if needle:
            text = "\n".join(ln for ln in text.splitlines() if needle in ln.lower())
        return text

    def _render(self) -> None:
        buf = self.view.get_buffer()
        buf.set_text(self._visible_text())
        if self.follow.get_active():
            mark = buf.create_mark(None, buf.get_end_iter(), False)
            self.view.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
            buf.delete_mark(mark)

    def _copy(self, _b: Gtk.Button) -> None:
        self.win.copy_text(self._visible_text(), "Log copied")

    def _clear(self, _b: Gtk.Button) -> None:
        if self.source_key == ACTIVITY:
            self._texts[ACTIVITY] = ""
            self._render()
