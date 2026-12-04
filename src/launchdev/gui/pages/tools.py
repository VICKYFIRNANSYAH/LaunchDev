"""Tools page: quick links, terminals, folders and clipboard helpers."""

from __future__ import annotations

from gi.repository import Adw, Gtk

from launchdev.core.config import default_config_path

from .base import Page, page_box, scrolled

CONFIG_TEMPLATE = """# LaunchDev configuration (all keys optional)
# stacks_dir = "/opt/stacks"
# projects_dir = "~/Projects"
# projects_exclude = []
# poll_interval = 3
"""


class ToolsPage(Page):
    page_id = "tools"
    title = "Tools"
    icon = "applications-engineering-symbolic"

    def __init__(self, win) -> None:
        super().__init__(win)
        body = page_box(18)
        defs = list(win.manager.registry)
        cfg = win.manager.config

        links = [d for d in defs if d.url]
        if links:
            g = self._group("Open in browser", "Quick links to your running services")
            for d in links:
                self._row(g, f"Open {d.display_name}", d.url or "", "web-browser-symbolic",
                          lambda d=d: win.open_service_url(d))  # fmt: skip
            body.append(g)

        g = self._group("Terminals", "Opens your terminal app. Services must be running.")
        for d in defs:
            if d.client_command:
                self._row(g, d.client_label, f"Interactive client inside {d.display_name}",
                          "drive-harddisk-symbolic", lambda d=d: win.service_action(d, "client"))  # fmt: skip
        for d in defs:
            self._row(g, f"Shell in {d.display_name}", "bash/sh inside the container",
                      "utilities-terminal-symbolic", lambda d=d: win.service_action(d, "shell"))  # fmt: skip
        self._row(g, "Terminal in projects folder", str(cfg.projects_dir),
                  "utilities-terminal-symbolic", lambda: win.open_terminal_in(cfg.projects_dir))  # fmt: skip
        body.append(g)

        g = self._group("Files and editors")
        self._row(g, "Open projects folder", str(cfg.projects_dir), "folder-open-symbolic",
                  lambda: win.open_folder(cfg.projects_dir))  # fmt: skip
        self._row(g, "Open projects in VS Code", "Requires the 'code' command", "document-edit-symbolic",
                  lambda: win.open_in_editor(cfg.projects_dir))  # fmt: skip
        self._row(g, "Edit config.toml", str(default_config_path()), "document-properties-symbolic",
                  self._edit_config)  # fmt: skip
        self._row(g, "Service definitions folder", str(cfg.services_dir), "folder-symbolic",
                  self._open_services_dir)  # fmt: skip
        body.append(g)

        ported = [d for d in defs if d.ports]
        if ported:
            g = self._group("Copy to clipboard", "Connection addresses (no passwords)")
            for d in ported:
                for port in d.ports:
                    addr = f"127.0.0.1:{port}"
                    self._row(g, f"{d.display_name} address", addr, "edit-copy-symbolic",
                              lambda a=addr: win.copy_text(a, f"Copied {a}"))  # fmt: skip
            body.append(g)
        self.append(scrolled(body, 800))

    @staticmethod
    def _group(title: str, description: str = "") -> Adw.PreferencesGroup:
        return Adw.PreferencesGroup(title=title, description=description)

    @staticmethod
    def _row(group: Adw.PreferencesGroup, title: str, subtitle: str, icon: str, cb) -> None:
        row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True)
        row.add_prefix(Gtk.Image.new_from_icon_name(icon))
        row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        row.connect("activated", lambda _r: cb())
        group.add(row)

    def _edit_config(self) -> None:
        path = default_config_path()
        try:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(CONFIG_TEMPLATE, encoding="utf-8")
        except OSError as exc:
            self.win.toast(f"Cannot create {path}: {exc}", long=True)
            return
        self.win.open_file(path)

    def _open_services_dir(self) -> None:
        d = self.win.manager.config.services_dir
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.win.toast(f"Cannot create {d}: {exc}", long=True)
            return
        self.win.open_folder(d)
