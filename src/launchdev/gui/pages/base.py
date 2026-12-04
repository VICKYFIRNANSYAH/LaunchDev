"""Base class and helpers shared by all pages."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import Adw, Gtk

if TYPE_CHECKING:
    from launchdev.core.inventory import Snapshot

    from ..window import MainWindow


class Page(Gtk.Box):
    """A sidebar destination. ``refresh`` runs on every poll while the page is visible."""

    page_id = ""
    title = ""
    icon = "view-grid-symbolic"

    def __init__(self, win: MainWindow) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win

    def on_shown(self) -> None:
        """Called when the user navigates to this page."""

    def refresh(self, snapshot: Snapshot | None) -> None:
        """Called after every successful poll while visible."""

    def header_widgets(self) -> list[Gtk.Widget]:
        """Extra widgets placed at the end of the content header bar."""
        return []


def scrolled(child: Gtk.Widget, max_width: int = 1000) -> Gtk.ScrolledWindow:
    clamp = Adw.Clamp(maximum_size=max_width, tightening_threshold=max_width - 300, child=child)
    sw = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
    sw.set_child(clamp)
    return sw


def page_box(spacing: int = 18) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.set_margin_top(18)
    box.set_margin_bottom(18)
    box.set_margin_start(16)
    box.set_margin_end(16)
    return box


def empty_status(icon: str, title: str, description: str = "") -> Adw.StatusPage:
    return Adw.StatusPage(icon_name=icon, title=title, description=description, vexpand=True)


def search_entry(placeholder: str) -> Gtk.SearchEntry:
    entry = Gtk.SearchEntry(placeholder_text=placeholder, hexpand=True)
    return entry
