"""Settings page: theme and read-only view of the effective configuration."""

from __future__ import annotations

from gi.repository import Adw, Gtk

from launchdev import __version__
from launchdev.core.config import default_config_path

from ..state import save_state
from .base import Page, page_box, scrolled

THEMES = [("default", "System"), ("light", "Light"), ("dark", "Dark")]
_SCHEMES = {
    "default": Adw.ColorScheme.DEFAULT,
    "light": Adw.ColorScheme.FORCE_LIGHT,
    "dark": Adw.ColorScheme.FORCE_DARK,
}


def apply_theme(name: str) -> None:
    Adw.StyleManager.get_default().set_color_scheme(_SCHEMES.get(name, Adw.ColorScheme.DEFAULT))


class SettingsPage(Page):
    page_id = "settings"
    title = "Settings"
    icon = "preferences-system-symbolic"

    def __init__(self, win, theme: str) -> None:
        super().__init__(win)
        cfg = win.manager.config
        body = page_box(18)

        look = Adw.PreferencesGroup(title="Appearance")
        combo = Adw.ComboRow(title="Theme", subtitle="Follow the system or force light/dark")
        combo.set_model(Gtk.StringList.new([label for _k, label in THEMES]))
        combo.set_selected(next((i for i, (k, _l) in enumerate(THEMES) if k == theme), 0))
        combo.connect("notify::selected", self._theme_changed)
        look.add(combo)
        body.append(look)

        self.engine_row = Adw.ActionRow(
            title="Docker engine", subtitle=win.docker_version or "unknown"
        )
        info = Adw.PreferencesGroup(
            title="Configuration",
            description="Edit the file under Tools → Edit config.toml, then restart LaunchDev.",
        )
        info.add(self.engine_row)
        for title, value in (
            (
                "Config file",
                str(cfg.source or default_config_path())
                + ("" if cfg.source else "  (not created)"),
            ),
            ("Stacks folder", str(cfg.stacks_dir)),
            ("Projects folder", str(cfg.projects_dir)),
            ("Service definitions", str(cfg.services_dir)),
            ("Docker binary", cfg.docker_bin),
            ("Refresh interval", f"{cfg.poll_interval} s"),
        ):
            row = Adw.ActionRow(title=title, subtitle=value)
            row.set_subtitle_selectable(True)
            info.add(row)
        body.append(info)

        about = Adw.PreferencesGroup(title="About")
        row = Adw.ActionRow(
            title="LaunchDev", subtitle=f"Version {__version__} · MIT license", activatable=True
        )
        row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        row.connect("activated", lambda _r: win.get_application().activate_action("about", None))
        about.add(row)
        body.append(about)
        self.append(scrolled(body, 760))

    def set_engine(self, version: str) -> None:
        self.engine_row.set_subtitle(version or "unknown")

    def _theme_changed(self, combo: Adw.ComboRow, _p: object) -> None:
        key = THEMES[combo.get_selected()][0]
        apply_theme(key)
        save_state(theme=key)
