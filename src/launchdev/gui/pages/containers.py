"""All Docker containers (like Docker Desktop's Containers tab) with safe actions."""

from __future__ import annotations

from gi.repository import Adw, Gtk

from launchdev.core.inventory import ContainerInfo, Snapshot

from ..widgets import icon_button, set_state_class
from .base import Page, empty_status, page_box, scrolled, search_entry


class ContainersPage(Page):
    page_id = "containers"
    title = "Containers"
    icon = "package-x-generic-symbolic"

    def __init__(self, win) -> None:
        super().__init__(win)
        self._items: list[ContainerInfo] = []
        self._signature: tuple = ()
        self._busy: set[str] = set()
        body = page_box(12)
        self.search = search_entry("Filter containers")
        self.search.connect("search-changed", lambda _e: self._render(force=True))
        body.append(self.search)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        body.append(self.list)
        self.empty = empty_status("package-x-generic-symbolic", "No containers")
        body.append(self.empty)
        self.append(scrolled(body))

    def on_shown(self) -> None:
        if self.win.snapshot:
            self.refresh(self.win.snapshot)

    def refresh(self, snapshot: Snapshot | None) -> None:
        if snapshot is not None:
            self._items = snapshot.containers
            self._render()

    def _render(self, force: bool = False) -> None:
        needle = self.search.get_text().strip().lower()
        shown = [
            c
            for c in self._items
            if needle in c.name.lower() or needle in c.image.lower() or needle in c.project.lower()
        ]
        signature = (tuple(shown), tuple(sorted(self._busy)))
        if signature == self._signature and not force:
            return
        self._signature = signature
        while (row := self.list.get_first_child()) is not None:
            self.list.remove(row)
        for c in shown:
            self.list.append(self._row(c))
        self.list.set_visible(bool(shown))
        self.empty.set_visible(not shown)
        self.empty.set_description("" if self._items else "Docker reports no containers yet.")

    def _row(self, c: ContainerInfo) -> Adw.ActionRow:
        ports = c.ports.replace("/tcp", "") if c.ports else "no published ports"
        sub = f"{c.image} · {ports} · {c.status}"
        row = Adw.ActionRow(title=c.name, subtitle=sub)
        row.set_subtitle_lines(2)
        dot = Gtk.Label(label="●")
        dot.add_css_class("dot")
        set_state_class(dot, c.state)
        row.add_prefix(dot)
        if c.project:
            badge = Gtk.Label(label=c.project, valign=Gtk.Align.CENTER)
            badge.add_css_class("kind-badge")
            row.add_suffix(badge)
        busy = c.id in self._busy
        if c.running:
            toggle = icon_button("media-playback-stop-symbolic", "Stop")
            toggle.connect("clicked", lambda _b: self._act(c, "stop"))
            restart = icon_button("view-refresh-symbolic", "Restart")
            restart.connect("clicked", lambda _b: self._act(c, "restart"))
            restart.set_sensitive(not busy)
            row.add_suffix(restart)
        else:
            toggle = icon_button("media-playback-start-symbolic", "Start")
            toggle.connect("clicked", lambda _b: self._act(c, "start"))
        toggle.set_sensitive(not busy)
        row.add_suffix(toggle)
        logs = icon_button("text-x-generic-symbolic", "View logs")
        logs.connect("clicked", lambda _b: self.win.show_logs(f"container:{c.name}"))
        row.add_suffix(logs)
        return row

    def _act(self, c: ContainerInfo, action: str) -> None:
        self._busy.add(c.id)
        self._render(force=True)
        self.win.log(f"{action.capitalize()} container {c.name}")

        def work() -> None:
            self.win.inventory.container_action(c.id, action)

        def done(_res, error) -> None:
            self._busy.discard(c.id)
            if error is not None:
                self.win.report_error(error)
            else:
                self.win.toast(f"{c.name}: {action} done")
            self.win.refresh()
            self._render(force=True)

        from ..worker import run_async

        run_async(work, done)
