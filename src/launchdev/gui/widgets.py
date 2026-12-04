"""Reusable widgets: service card, stat tile, helpers."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import Adw, Gtk, Pango

from launchdev.core import ServiceDef, ServiceStatus, State

STATE_LABELS = {
    State.RUNNING: "Running",
    State.STOPPED: "Stopped",
    State.STARTING: "Starting…",
    State.UNHEALTHY: "Unhealthy",
    State.UNKNOWN: "Unknown",
}
_STATE_CLASSES = [f"state-{s.value}" for s in State]


def set_state_class(widget: Gtk.Widget, state: State | str) -> None:
    for css in _STATE_CLASSES:
        widget.remove_css_class(css)
    value = state.value if isinstance(state, State) else state
    widget.add_css_class(f"state-{value}")


def label_accessible(widget: Gtk.Widget, text: str) -> None:
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])


def icon_button(icon: str, tooltip: str, *, css: tuple[str, ...] = ("flat",)) -> Gtk.Button:
    btn = Gtk.Button(icon_name=icon, tooltip_text=tooltip, valign=Gtk.Align.CENTER)
    label_accessible(btn, tooltip)
    for c in css:
        btn.add_css_class(c)
    return btn


def make_toast(message: str, *, long: bool = False) -> Adw.Toast:
    toast = Adw.Toast.new(message)
    toast.set_timeout(8 if long else 4)
    return toast


class StatTile(Gtk.Box):
    """Big number with a caption, like the summary tiles in Docker Desktop."""

    def __init__(self, icon: str, caption: str) -> None:
        super().__init__(spacing=12)
        self.add_css_class("card")
        self.add_css_class("stat-tile")
        img = Gtk.Image.new_from_icon_name(icon)
        img.set_pixel_size(22)
        img.add_css_class("card-icon")
        img.set_valign(Gtk.Align.CENTER)
        self.append(img)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.value = Gtk.Label(label="–", xalign=0)
        self.value.add_css_class("stat-value")
        cap = Gtk.Label(label=caption, xalign=0)
        cap.add_css_class("dim-label")
        cap.add_css_class("caption")
        box.append(self.value)
        box.append(cap)
        self.append(box)

    def set_value(self, text: str) -> None:
        self.value.set_label(text)


class ServiceCard(Gtk.Box):
    """One card per service: status pill, ports, start/stop, open-URL, and a ⋮ menu."""

    def __init__(
        self,
        definition: ServiceDef,
        on_toggle: Callable[[ServiceDef, bool], None],
        on_open: Callable[[ServiceDef], None],
        on_action: Callable[[ServiceDef, str], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.definition = definition
        self.state = State.UNKNOWN
        self._busy = False
        self._locked = False
        self._on_toggle = on_toggle
        self.add_css_class("card")
        self.add_css_class("service-card")
        self.set_hexpand(True)

        header = Gtk.Box(spacing=12)
        icon = Gtk.Image.new_from_icon_name(definition.icon)
        icon.set_pixel_size(24)
        icon.add_css_class("card-icon")
        icon.set_valign(Gtk.Align.CENTER)
        header.append(icon)

        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = Gtk.Label(label=definition.display_name, xalign=0, wrap=True)
        title.add_css_class("service-title")
        titles.append(title)
        if definition.description:
            sub = Gtk.Label(label=definition.description, xalign=0, wrap=True)
            sub.add_css_class("dim-label")
            sub.add_css_class("caption")
            titles.append(sub)
        header.append(titles)

        right = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        self.spinner = Gtk.Spinner(visible=False)
        right.append(self.spinner)
        self.pill = Gtk.Label(label=STATE_LABELS[State.UNKNOWN])
        self.pill.add_css_class("status-pill")
        right.append(self.pill)
        header.append(right)
        self.append(header)

        if definition.ports:
            chips = Gtk.Box(spacing=6)
            for port in definition.ports:
                chip = Gtk.Label(label=f"127.0.0.1:{port}", selectable=True)
                chip.add_css_class("port-chip")
                chips.append(chip)
            self.append(chips)
        self.detail = Gtk.Label(label="", xalign=0, wrap=True, ellipsize=Pango.EllipsizeMode.END)
        self.detail.add_css_class("dim-label")
        self.detail.add_css_class("caption")
        self.append(self.detail)

        actions = Gtk.Box(spacing=8)
        self.toggle_btn = Gtk.Button(label="Start", hexpand=True)
        self.toggle_btn.add_css_class("pill")
        self.toggle_btn.connect(
            "clicked", lambda _b: self._on_toggle(definition, not self.state.is_active)
        )
        actions.append(self.toggle_btn)

        self.open_btn = icon_button("web-browser-symbolic", "Open in browser", css=("circular",))
        self.open_btn.set_visible(bool(definition.url))
        self.open_btn.connect("clicked", lambda _b: on_open(definition))
        actions.append(self.open_btn)

        self.menu_btn = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text="More actions")
        label_accessible(self.menu_btn, "More actions")
        self.menu_btn.add_css_class("circular")
        self.menu_btn.set_valign(Gtk.Align.CENTER)
        popover = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        entries = [("restart", "Restart", "view-refresh-symbolic"),
                   ("shell", "Open shell", "utilities-terminal-symbolic")]  # fmt: skip
        if definition.client_command:
            entries.append(("client", definition.client_label, "drive-harddisk-symbolic"))
        entries.append(("logs", "View logs", "text-x-generic-symbolic"))
        for key, text, icon_name in entries:
            row = Gtk.Button(halign=Gtk.Align.FILL)
            row.add_css_class("flat")
            content = Gtk.Box(spacing=8)
            content.append(Gtk.Image.new_from_icon_name(icon_name))
            content.append(Gtk.Label(label=text, xalign=0))
            row.set_child(content)
            row.connect("clicked", self._menu_clicked, popover, key)
            box.append(row)
        popover.set_child(box)
        self.menu_btn.set_popover(popover)
        self._on_action = on_action
        actions.append(self.menu_btn)
        self.append(actions)
        self.update(ServiceStatus(definition.name, State.UNKNOWN, ""))

    def _menu_clicked(self, _btn: Gtk.Button, popover: Gtk.Popover, key: str) -> None:
        popover.popdown()
        self._on_action(self.definition, key)

    def update(self, status: ServiceStatus) -> None:
        self.state = status.state
        self.pill.set_label(STATE_LABELS[status.state])
        set_state_class(self.pill, status.state)
        set_state_class(self, status.state)
        self.detail.set_label(status.detail)
        self.detail.set_tooltip_text(status.detail or None)
        self.detail.set_visible(bool(status.detail))
        if status.state.is_active:
            self.toggle_btn.set_label("Stop")
            self.toggle_btn.remove_css_class("suggested-action")
        else:
            self.toggle_btn.set_label("Start")
            self.toggle_btn.add_css_class("suggested-action")
        self.open_btn.set_sensitive(status.state is State.RUNNING)
        self._refresh_sensitivity()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.spinner.set_visible(busy)
        self.spinner.set_spinning(busy)
        self._refresh_sensitivity()

    def set_locked(self, locked: bool) -> None:
        """Disable actions while *any* operation runs (prevents overlapping docker calls)."""
        self._locked = locked
        self._refresh_sensitivity()

    def _refresh_sensitivity(self) -> None:
        self.toggle_btn.set_sensitive(
            not self._busy and not self._locked and self.state is not State.UNKNOWN
        )
