"""Read-only Images and Volumes pages."""

from __future__ import annotations

from typing import Any

from gi.repository import Adw, Gtk

from launchdev.core.inventory import Snapshot

from ..widgets import icon_button
from ..worker import run_async
from .base import Page, empty_status, page_box, scrolled, search_entry


class _ListPage(Page):
    empty_title = "Nothing here"
    note = ""

    def __init__(self, win) -> None:
        super().__init__(win)
        self._items: list[Any] = []
        body = page_box(12)
        if self.note:
            note = Gtk.Label(label=self.note, xalign=0, wrap=True)
            note.add_css_class("dim-label")
            body.append(note)
        self.search = search_entry("Filter")
        self.search.connect("search-changed", lambda _e: self._render())
        body.append(self.search)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        body.append(self.list)
        self.empty = empty_status(self.icon, self.empty_title)
        body.append(self.empty)
        self.append(scrolled(body))

    def key(self, item: Any) -> str:
        raise NotImplementedError

    def make_row(self, item: Any) -> Adw.ActionRow:
        raise NotImplementedError

    def set_items(self, items: list[Any]) -> None:
        self._items = items
        self._render()

    def _render(self) -> None:
        while (row := self.list.get_first_child()) is not None:
            self.list.remove(row)
        needle = self.search.get_text().strip().lower()
        shown = [i for i in self._items if needle in self.key(i).lower()]
        for item in shown:
            self.list.append(self.make_row(item))
        self.list.set_visible(bool(shown))
        self.empty.set_visible(not shown)

    def copy_button(self, text: str, what: str) -> Gtk.Button:
        btn = icon_button("edit-copy-symbolic", f"Copy {what}")
        btn.connect("clicked", lambda _b: self.win.copy_text(text, f"Copied {what}"))
        return btn


class ImagesPage(_ListPage):
    page_id = "images"
    title = "Images"
    icon = "drive-harddisk-symbolic"
    empty_title = "No images"
    note = "Images pulled on this machine. LaunchDev never deletes images."

    def key(self, item) -> str:
        return item.name

    def make_row(self, i) -> Adw.ActionRow:
        row = Adw.ActionRow(title=i.name, subtitle=f"{i.id} · {i.created}")
        size = Gtk.Label(label=i.size, valign=Gtk.Align.CENTER)
        size.add_css_class("kind-badge")
        row.add_suffix(size)
        row.add_suffix(self.copy_button(i.name, "image name"))
        return row

    def on_shown(self) -> None:
        if self.win.snapshot:
            self.refresh(self.win.snapshot)

    def refresh(self, snapshot: Snapshot | None) -> None:
        if snapshot is not None:
            self.set_items(snapshot.images)


class VolumesPage(_ListPage):
    page_id = "volumes"
    title = "Volumes"
    icon = "folder-open-symbolic"
    empty_title = "No volumes"
    note = (
        "Docker volumes hold your data (e.g. the MySQL database). They are never removed from here."
    )

    def key(self, item) -> str:
        return item.name

    def make_row(self, v) -> Adw.ActionRow:
        row = Adw.ActionRow(title=v.name, subtitle=f"driver: {v.driver}")
        row.add_suffix(self.copy_button(v.name, "volume name"))
        return row

    def header_widgets(self) -> list[Gtk.Widget]:
        btn = icon_button("view-refresh-symbolic", "Reload volumes")
        btn.connect("clicked", lambda _b: self.load())
        return [btn]

    def on_shown(self) -> None:
        self.load()

    def load(self) -> None:
        run_async(self.win.inventory.volumes, self._done)

    def _done(self, result, error) -> None:
        if error is not None:
            self.win.report_error(error)
        else:
            self.set_items(result or [])
