"""Services dashboard: hero summary, stat tiles and one card per service."""

from __future__ import annotations

from gi.repository import Gtk

from launchdev.core import ServiceDef, ServiceStatus, State
from launchdev.core.inventory import Snapshot

from ..widgets import ServiceCard, StatTile
from .base import Page, empty_status, page_box, scrolled


class DashboardPage(Page):
    page_id = "services"
    title = "Services"
    icon = "view-grid-symbolic"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.cards: dict[str, ServiceCard] = {}
        body = page_box()

        hero = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False)
        hero.set_min_children_per_line(1)
        hero.set_max_children_per_line(2)
        hero.set_column_spacing(16)
        hero.set_row_spacing(12)
        hero.add_css_class("hero")
        text = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True, valign=Gtk.Align.CENTER
        )
        self.hero_title = Gtk.Label(label="Local stack", xalign=0, wrap=True)
        self.hero_title.add_css_class("hero-title")
        self.hero_sub = Gtk.Label(label="Checking Docker…", xalign=0, wrap=True)
        self.hero_sub.add_css_class("dim-label")
        text.append(self.hero_title)
        text.append(self.hero_sub)
        hero.append(text)

        buttons = Gtk.Box(spacing=10, valign=Gtk.Align.CENTER, halign=Gtk.Align.END)
        self.start_btn = Gtk.Button(label="Start All", action_name="win.start-all")
        self.stop_btn = Gtk.Button(label="Stop All", action_name="win.stop-all")
        for btn, css in (
            (self.start_btn, "suggested-action"),
            (self.stop_btn, "destructive-action"),
        ):
            for c in ("pill", css, "big-action"):
                btn.add_css_class(c)
            buttons.append(btn)
        hero.append(buttons)
        hero_wrap = Gtk.Box()
        hero_wrap.append(hero)
        hero.set_hexpand(True)
        body.append(hero_wrap)

        tiles = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True)
        tiles.set_min_children_per_line(1)
        tiles.set_max_children_per_line(4)
        tiles.set_column_spacing(12)
        tiles.set_row_spacing(12)
        self.t_running = StatTile("emblem-ok-symbolic", "Services running")
        self.t_containers = StatTile("package-x-generic-symbolic", "Containers")
        self.t_images = StatTile("drive-harddisk-symbolic", "Images")
        self.t_engine = StatTile("applications-engineering-symbolic", "Docker engine")
        for t in (self.t_running, self.t_containers, self.t_images, self.t_engine):
            tiles.append(t)
        body.append(tiles)

        section = Gtk.Label(label="Services", xalign=0)
        section.add_css_class("section-title")
        body.append(section)

        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True)
        self.flow.set_min_children_per_line(1)
        self.flow.set_max_children_per_line(3)
        self.flow.set_column_spacing(12)
        self.flow.set_row_spacing(12)
        self.flow.set_valign(Gtk.Align.START)
        for d in win.manager.registry:
            card = ServiceCard(d, win.on_toggle_service, win.open_service_url, self._card_action)
            self.cards[d.name] = card
            self.flow.append(card)
        body.append(self.flow)
        if not self.cards:
            body.append(
                empty_status(
                    "dialog-information-symbolic",
                    "No services defined",
                    "Add a *.toml definition to ~/.config/launchdev/services.d",
                )
            )
        self.append(scrolled(body))

    def _card_action(self, d: ServiceDef, action: str) -> None:
        self.win.service_action(d, action)

    def set_busy(self, names: list[str], busy: bool) -> None:
        for n in names:
            if n in self.cards:
                self.cards[n].set_busy(busy)

    def set_locked(self, locked: bool) -> None:
        for c in self.cards.values():
            c.set_locked(locked)

    def show_error(self) -> None:
        for name, card in self.cards.items():
            card.update(ServiceStatus(name, State.UNKNOWN))
        self.hero_title.set_label("Docker unavailable")
        self.hero_sub.set_label("Fix the problem shown in the banner, then press Retry.")
        for t in (self.t_running, self.t_containers, self.t_images, self.t_engine):
            t.set_value("–")

    def refresh(self, snapshot: Snapshot | None) -> None:
        if snapshot is None:
            return
        running = 0
        for s in snapshot.statuses:
            if s.name in self.cards:
                self.cards[s.name].update(s)
            running += s.state is State.RUNNING
        total = len(snapshot.statuses)
        if total and running == total:
            self.hero_title.set_label("All services running")
            self.hero_sub.set_label("Your stack is up. Open a project or a service from below.")
        elif running:
            self.hero_title.set_label(f"{running} of {total} services running")
            self.hero_sub.set_label("Some services are stopped or still starting.")
        else:
            self.hero_title.set_label("Stack is stopped")
            self.hero_sub.set_label(
                "Press Start All to launch MySQL, the web server and phpMyAdmin."
            )
        self.t_running.set_value(f"{running} / {total}")
        self.t_containers.set_value(
            f"{sum(c.running for c in snapshot.containers)} / {len(snapshot.containers)}"
        )
        self.t_images.set_value(str(len(snapshot.images)))
        self.t_engine.set_value(self.win.docker_version or "–")
