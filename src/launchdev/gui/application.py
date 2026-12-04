"""Adw.Application subclass: global actions, CSS, icons."""

from __future__ import annotations

from importlib import resources

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from launchdev import APP_ID, __version__
from launchdev.core import LaunchDevError, ServiceManager, load_config

from .window import MainWindow


class LaunchDevApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        GLib.set_application_name("LaunchDev")
        GLib.set_prgname(APP_ID)
        self.manager: ServiceManager | None = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            icons = Gtk.IconTheme.get_for_display(display)
            icons.add_search_path(str(resources.files("launchdev") / "data" / "icons"))
            provider = Gtk.CssProvider()
            css = (resources.files("launchdev.gui") / "style.css").read_text(encoding="utf-8")
            provider.load_from_string(css)
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        Gtk.Window.set_default_icon_name(APP_ID)

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)
        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._show_about)
        self.add_action(about_action)
        self.set_accels_for_action("app.quit", ["<Primary>q"])
        self.set_accels_for_action("win.refresh", ["F5", "<Primary>r"])
        self.set_accels_for_action("win.show-logs", ["<Primary>l"])
        self.set_accels_for_action("win.start-all", ["<Primary>Return"])
        self.set_accels_for_action("win.stop-all", ["<Primary><Shift>Return"])

    def do_activate(self) -> None:
        win = self.props.active_window
        if win is None:
            try:
                config = load_config()
                self.manager = ServiceManager(config)
            except LaunchDevError as exc:
                self._fatal(exc)
                return
            win = MainWindow(self, self.manager)
        win.present()

    def _fatal(self, exc: LaunchDevError) -> None:
        dialog = Adw.AlertDialog(heading="LaunchDev cannot start", body=exc.message)
        if exc.hint:
            dialog.set_body(f"{exc.message}\n\n{exc.hint}")
        dialog.add_response("quit", "Quit")
        dialog.connect("response", lambda *_: self.quit())
        # An AlertDialog needs a parent window; use a throwaway one.
        parent = Adw.ApplicationWindow(application=self)
        parent.present()
        dialog.present(parent)

    def _show_about(self, *_args: object) -> None:
        about = Adw.AboutDialog(
            application_name="LaunchDev",
            application_icon=APP_ID,
            version=__version__,
            developer_name="VICKYFIRNANSYAH",
            license_type=Gtk.License.MIT_X11,
            website="https://github.com/VICKYFIRNANSYAH/LaunchDev",
            issue_url="https://github.com/VICKYFIRNANSYAH/LaunchDev/issues",
            comments=(
                "A Laragon-style local dev stack for Linux:\n"
                "MySQL, PHP web server and phpMyAdmin via Docker Compose."
            ),
            copyright="© 2026 VICKYFIRNANSYAH",
        )
        about.present(self.props.active_window)
