"""Projects page: scan the projects folder, open site / editor / terminal / folder."""

from __future__ import annotations

from gi.repository import Adw, Gtk

from launchdev.core.projects import Project, project_url, scan_projects

from ..widgets import icon_button
from .base import Page, empty_status, page_box, scrolled, search_entry


class ProjectsPage(Page):
    page_id = "projects"
    title = "Projects"
    icon = "folder-symbolic"

    def __init__(self, win) -> None:
        super().__init__(win)
        self._projects: list[Project] = []
        self._loading = False
        body = page_box(12)
        self.path_label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.path_label.add_css_class("dim-label")
        body.append(self.path_label)
        self.search = search_entry("Filter projects")
        self.search.connect("search-changed", lambda _e: self._render())
        body.append(self.search)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        body.append(self.list)
        self.empty = empty_status("folder-symbolic", "No projects found")
        self.empty.set_visible(False)
        body.append(self.empty)
        self.append(scrolled(body))

    def header_widgets(self) -> list[Gtk.Widget]:
        btn = icon_button("view-refresh-symbolic", "Rescan projects")
        btn.connect("clicked", lambda _b: self.scan())
        return [btn]

    def on_shown(self) -> None:
        self.scan()

    def scan(self) -> None:
        if self._loading:
            return
        self._loading = True
        cfg = self.win.manager.config
        self.path_label.set_label(f"Scanning {cfg.projects_dir}")

        def done(result, error) -> None:
            self._loading = False
            self._projects = result or []
            if error is not None:
                self.win.toast(f"Could not scan projects: {error}", long=True)
            self._render()

        from ..worker import run_async

        run_async(lambda: scan_projects(cfg.projects_dir, cfg.projects_exclude), done)

    def _render(self) -> None:
        cfg = self.win.manager.config
        self.path_label.set_label(f"{cfg.projects_dir} · {len(self._projects)} project(s)")
        while (row := self.list.get_first_child()) is not None:
            self.list.remove(row)
        needle = self.search.get_text().strip().lower()
        shown = [p for p in self._projects if needle in p.rel.lower() or needle in p.kind.lower()]
        for p in shown:
            self.list.append(self._row(p))
        self.empty.set_visible(not shown)
        self.list.set_visible(bool(shown))
        if not shown:
            exists = cfg.projects_dir.is_dir()
            self.empty.set_title("No matching projects" if self._projects else "No projects found")
            self.empty.set_description(
                "Try a different filter." if self._projects else
                (f"Put project folders in {cfg.projects_dir}." if exists else
                 f"{cfg.projects_dir} does not exist. Set projects_dir in config.toml.")
            )  # fmt: skip

    def _row(self, p: Project) -> Adw.ActionRow:
        row = Adw.ActionRow(title=p.name, subtitle=f"{p.kind} · {p.rel}")
        row.set_title_selectable(False)
        for icon, tip, cb in (
            ("web-browser-symbolic", "Open site", lambda: self.win.open_project_site(p)),
            ("document-edit-symbolic", "Open in VS Code", lambda: self.win.open_in_editor(p.path)),
            (
                "utilities-terminal-symbolic",
                "Open terminal here",
                lambda: self.win.open_terminal_in(p.path),
            ),
            ("folder-open-symbolic", "Show in files", lambda: self.win.open_folder(p.path)),
        ):
            btn = icon_button(icon, tip)
            btn.connect("clicked", lambda _b, cb=cb: cb())
            row.add_suffix(btn)
        return row


__all__ = ["ProjectsPage", "project_url"]
