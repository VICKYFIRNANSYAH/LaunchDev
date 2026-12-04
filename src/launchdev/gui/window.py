"""Main window: sidebar navigation + pages, polling, and shared actions for the pages."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk

from launchdev import APP_ID
from launchdev.core import LaunchDevError, ServiceDef, ServiceManager, ServiceStatus, State, desktop
from launchdev.core.inventory import Inventory, Snapshot, take_snapshot
from launchdev.core.projects import Project, project_url

from .pages.base import Page
from .pages.containers import ContainersPage
from .pages.dashboard import DashboardPage
from .pages.inventory_pages import ImagesPage, VolumesPage
from .pages.logs import LogsPage
from .pages.projects import ProjectsPage
from .pages.settings import SettingsPage, apply_theme
from .pages.tools import ToolsPage
from .state import load_state, save_state
from .widgets import make_toast, set_state_class
from .worker import run_async

DEFAULT_SIZE = (1000, 680)
SECTIONS = {"services": "Workspace", "containers": "Docker", "logs": "Utilities", "settings": "App"}


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, manager: ServiceManager) -> None:
        state = load_state()
        w, h = state.get("width"), state.get("height")
        if not (
            isinstance(w, int) and isinstance(h, int) and 360 <= w <= 4000 and 300 <= h <= 4000
        ):
            w, h = DEFAULT_SIZE
        super().__init__(application=app, default_width=w, default_height=h)
        self.set_title("LaunchDev")
        self.set_size_request(360, 440)
        self.manager = manager
        self.config = manager.config
        self.inventory = Inventory(manager.runner)
        self.snapshot: Snapshot | None = None
        self.docker_version = ""
        self.op_running = False
        self._polling = False
        self._docker_ok: bool | None = None
        self._header_extras: list[Gtk.Widget] = []

        theme = state.get("theme", "default") if isinstance(state.get("theme"), str) else "default"
        apply_theme(theme)

        self.dashboard = DashboardPage(self)
        self.logs_page = LogsPage(self)
        self.settings_page = SettingsPage(self, theme)
        self.pages: list[Page] = [
            self.dashboard,
            ProjectsPage(self),
            ContainersPage(self),
            ImagesPage(self),
            VolumesPage(self),
            self.logs_page,
            ToolsPage(self),
            self.settings_page,
        ]
        self._by_id = {p.page_id: p for p in self.pages}

        self._build_ui()
        self._install_actions()
        for problem in manager.registry.problems:
            self.toast(problem, long=True)

        self.nav.select_row(self.nav.get_row_at_index(0))
        self.refresh()
        self._timer = GLib.timeout_add_seconds(self.config.poll_interval, self._tick)
        self.connect("close-request", self._on_close)

    # ------------------------------------------------------------------ build
    def _build_ui(self) -> None:
        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)
        self.split = Adw.OverlaySplitView(min_sidebar_width=220, max_sidebar_width=260)
        self.toasts.set_child(self.split)

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)

        # ---- sidebar
        side = Adw.ToolbarView()
        side_header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        brand = Gtk.Box(spacing=8)
        logo = Gtk.Image.new_from_icon_name(APP_ID)
        logo.set_pixel_size(26)
        name = Gtk.Label(label="LaunchDev")
        name.add_css_class("sidebar-title")
        brand.append(logo)
        brand.append(name)
        side_header.set_title_widget(brand)
        side.add_top_bar(side_header)

        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.nav.add_css_class("navigation-sidebar")
        self.nav.set_header_func(self._nav_header)
        for page in self.pages:
            row = Gtk.ListBoxRow()
            row.page_id = page.page_id  # type: ignore[attr-defined]
            row.add_css_class("sidebar-row")
            box = Gtk.Box(spacing=12)
            box.append(Gtk.Image.new_from_icon_name(page.icon))
            box.append(Gtk.Label(label=page.title, xalign=0))
            row.set_child(box)
            self.nav.append(row)
        self.nav.connect("row-selected", self._on_row_selected)
        nav_scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        nav_scroll.set_child(self.nav)
        side.set_content(nav_scroll)

        engine = Gtk.Box(spacing=8)
        engine.add_css_class("engine-box")
        self.engine_dot = Gtk.Label(label="●")
        self.engine_dot.add_css_class("engine-dot")
        set_state_class(self.engine_dot, "unknown")
        self.engine_label = Gtk.Label(label="Docker…", xalign=0, hexpand=True)
        self.engine_label.add_css_class("caption")
        engine.append(self.engine_dot)
        engine.append(self.engine_label)
        side.add_bottom_bar(engine)
        self.split.set_sidebar(side)

        # ---- content
        content = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.sidebar_toggle = Gtk.ToggleButton(icon_name="sidebar-show-symbolic")
        self.sidebar_toggle.set_tooltip_text("Show or hide the sidebar")
        self.split.bind_property(
            "show-sidebar", self.sidebar_toggle, "active",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE,
        )  # fmt: skip
        self.split.bind_property(
            "collapsed", self.sidebar_toggle, "visible", GObject.BindingFlags.SYNC_CREATE
        )
        header.pack_start(self.sidebar_toggle)
        self.title_widget = Adw.WindowTitle(title="Services", subtitle="")
        header.set_title_widget(self.title_widget)

        menu = Gio.Menu()
        menu.append("Refresh", "win.refresh")
        menu.append("About LaunchDev", "app.about")
        menu.append("Quit", "app.quit")
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu)
        menu_btn.set_tooltip_text("Main menu")
        header.pack_end(menu_btn)
        self.extras_box = Gtk.Box(spacing=4)
        header.pack_end(self.extras_box)
        content.add_top_bar(header)

        self.banner = Adw.Banner(title="", button_label="Retry")
        self.banner.connect("button-clicked", lambda _b: self.refresh())
        content.add_top_bar(self.banner)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        for page in self.pages:
            self.stack.add_named(page, page.page_id)
        content.set_content(self.stack)
        self.split.set_content(content)
        self._update_buttons()

    @staticmethod
    def _nav_header(row: Gtk.ListBoxRow, _before: Gtk.ListBoxRow | None) -> None:
        title = SECTIONS.get(getattr(row, "page_id", ""))
        if title:
            label = Gtk.Label(label=title.upper(), xalign=0)
            label.add_css_class("caption-heading")
            label.add_css_class("dim-label")
            label.set_margin_start(16)
            label.set_margin_top(12)
            label.set_margin_bottom(4)
            row.set_header(label)
        else:
            row.set_header(None)

    def _install_actions(self) -> None:
        def add(name: str, callback: Callable[[], Any]) -> None:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_: callback())
            self.add_action(action)

        add("refresh", self.refresh)
        add("start-all", lambda: self.run_operation("start", None))
        add("stop-all", lambda: self.run_operation("stop", None))
        add("show-logs", lambda: self.navigate("logs"))

    # --------------------------------------------------------------- navigation
    def navigate(self, page_id: str) -> None:
        for i, page in enumerate(self.pages):
            if page.page_id == page_id:
                self.nav.select_row(self.nav.get_row_at_index(i))
                return

    def _on_row_selected(self, _box: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        page = self._by_id[row.page_id]  # type: ignore[attr-defined]
        self.stack.set_visible_child_name(page.page_id)
        self.title_widget.set_title(page.title)
        while (child := self.extras_box.get_first_child()) is not None:
            self.extras_box.remove(child)
        for widget in page.header_widgets():
            self.extras_box.append(widget)
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)
        page.on_shown()
        if self.snapshot is not None:
            page.refresh(self.snapshot)

    def _current_page(self) -> Page:
        return self._by_id[self.stack.get_visible_child_name() or "services"]

    def show_logs(self, source_key: str) -> None:
        self.navigate("logs")
        self.logs_page.select(source_key)

    # ------------------------------------------------------------------ helpers
    def toast(self, message: str, *, long: bool = False) -> None:
        self.toasts.add_toast(make_toast(message, long=long))

    def log(self, message: str) -> None:
        self.logs_page.log_activity(message)

    def report_error(self, error: BaseException) -> None:
        if isinstance(error, LaunchDevError):
            self.toast(error.message, long=True)
            self.log(f"ERROR: {error.message}")
            if error.hint:
                self.log(f"hint: {error.hint}")
        else:
            self.toast(f"Unexpected error: {error}", long=True)
            self.log(f"ERROR: {error!r}")

    def copy_text(self, text: str, message: str = "Copied") -> None:
        self.get_clipboard().set(text)
        self.toast(message)

    def _launch(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except LaunchDevError as exc:
            self.report_error(exc)

    def open_url(self, url: str) -> None:
        launcher = Gtk.UriLauncher.new(url)

        def finished(source: Gtk.UriLauncher, res: Gio.AsyncResult) -> None:
            try:
                source.launch_finish(res)
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.toast(f"Could not open {url}: {exc.message}", long=True)

        launcher.launch(self, None, finished)

    def _open_gfile(self, path: Path) -> None:
        launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(str(path)))

        def finished(source: Gtk.FileLauncher, res: Gio.AsyncResult) -> None:
            try:
                source.launch_finish(res)
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.toast(f"Could not open {path}: {exc.message}", long=True)

        launcher.launch(self, None, finished)

    def open_folder(self, path: Path) -> None:
        if not path.is_dir():
            self.toast(f"Folder not found: {path}", long=True)
            return
        self._open_gfile(path)

    def open_file(self, path: Path) -> None:
        self._open_gfile(path)

    def open_in_editor(self, path: Path) -> None:
        self._launch(lambda: desktop.open_editor(path))

    def open_terminal_in(self, path: Path) -> None:
        self._launch(lambda: desktop.open_terminal((), path))

    def open_service_url(self, d: ServiceDef) -> None:
        if d.url:
            self.open_url(d.url)

    def open_project_site(self, project: Project) -> None:
        web = self.manager.registry.get("web") if "web" in self.manager.registry else None
        base = web.url if web and web.url else None
        if base is None:
            self.toast("No 'web' service with a url is defined.", long=True)
            return
        if self._state_of("web") is not State.RUNNING:
            self.toast("The web service is not running. Start it first.")
        self.open_url(project_url(base, project))

    def _state_of(self, name: str) -> State:
        if self.snapshot:
            for s in self.snapshot.statuses:
                if s.name == name:
                    return s.state
        return State.UNKNOWN

    # ---------------------------------------------------------- service actions
    def on_toggle_service(self, d: ServiceDef, start: bool) -> None:
        self.run_operation("start" if start else "stop", [d.name])

    def service_action(self, d: ServiceDef, action: str) -> None:
        if action == "restart":
            self.run_operation("restart", [d.name])
        elif action == "logs":
            self.show_logs(f"service:{d.name}")
        elif action in ("shell", "client"):
            if self._state_of(d.name) is not State.RUNNING:
                self.toast(f"Start {d.display_name} first.")
                return

            def go() -> None:
                argv = self.manager.exec_command(d.name, client=action == "client")
                desktop.open_terminal(argv)

            self._launch(go)

    # ----------------------------------------------------------------- polling
    def refresh(self) -> None:
        if self._polling:
            return
        self._polling = True

        def work() -> tuple[Snapshot, str]:
            snap = take_snapshot(self.manager, self.inventory)
            version = self.docker_version
            if not version:
                try:
                    version = self.inventory.version()
                except LaunchDevError:
                    version = ""
            return snap, version

        run_async(work, self._on_snapshot)

    def _tick(self) -> bool:
        if not self.op_running and self.get_visible():
            self.refresh()
        return GLib.SOURCE_CONTINUE

    def _on_snapshot(
        self, result: tuple[Snapshot, str] | None, error: BaseException | None
    ) -> None:
        self._polling = False
        if self.op_running:
            return  # the operation's completion triggers a fresh refresh
        if error is not None:
            self._show_problem(error)
            self._set_engine(False)
            self.dashboard.show_error()
            self.snapshot = None
        else:
            assert result is not None
            self.snapshot, version = result
            if version and version != self.docker_version:
                self.docker_version = version
                self.settings_page.set_engine(version)
            self.banner.set_revealed(False)
            self._set_engine(True)
            self.dashboard.refresh(self.snapshot)
            current = self._current_page()
            if current is not self.dashboard:
                current.refresh(self.snapshot)
        self._update_buttons()

    def _set_engine(self, ok: bool) -> None:
        self._docker_ok = ok
        if ok:
            set_state_class(self.engine_dot, "running")
            self.engine_label.set_label(
                f"Docker {self.docker_version} · running".replace("  ", " ")
            )
        else:
            set_state_class(self.engine_dot, "stopped")
            self.engine_label.set_label("Docker unavailable")

    def _show_problem(self, error: BaseException) -> None:
        if isinstance(error, LaunchDevError):
            text = error.message + (f"  {error.hint.splitlines()[0]}" if error.hint else "")
        else:
            text = f"Unexpected error: {error}"
        self.banner.set_title(text)
        self.banner.set_revealed(True)

    def _update_buttons(self) -> None:
        statuses = self.snapshot.statuses if self.snapshot else []
        states = [s.state for s in statuses]
        known = bool(states) and State.UNKNOWN not in states
        any_active = any(s.is_active for s in states)
        all_running = bool(states) and all(s is State.RUNNING for s in states)
        for name, enabled in (
            ("start-all", known and not all_running),
            ("stop-all", known and any_active),
        ):
            action = self.lookup_action(name)
            if action is not None:
                action.set_enabled(enabled and not self.op_running)
        self.dashboard.set_locked(self.op_running)
        running = sum(1 for s in states if s is State.RUNNING)
        self.title_widget.set_subtitle(
            f"{running} of {len(states)} services running" if known else ""
        )

    # -------------------------------------------------------------- operations
    def run_operation(self, kind: str, names: list[str] | None) -> None:
        if self.op_running:
            return
        try:
            resolved = self.manager.registry.resolve(names, with_deps=kind != "stop")
        except LaunchDevError as exc:
            self.toast(exc.message, long=True)
            return
        affected = [d.name for d in resolved]
        self.op_running = True
        self.dashboard.set_busy(affected, True)
        self._update_buttons()
        self.log(f"{kind.capitalize()} {', '.join(names) if names else 'all services'}")

        def progress(message: str) -> None:
            GLib.idle_add(lambda: (self.log(message), GLib.SOURCE_REMOVE)[1])

        operation = getattr(self.manager, kind)

        run_async(
            lambda: operation(names, progress=progress),
            lambda res, err: self._operation_done(kind, affected, res, err),
        )

    def _operation_done(
        self,
        kind: str,
        affected: list[str],
        result: list[ServiceStatus] | None,
        error: BaseException | None,
    ) -> None:
        self.op_running = False
        self.dashboard.set_busy(affected, False)
        if error is not None:
            self.report_error(error)
        else:
            bad = [s for s in result or [] if kind != "stop" and s.state is not State.RUNNING]
            if bad:
                self.toast(
                    "Not healthy: " + ", ".join(f"{s.name} ({s.state.value})" for s in bad),
                    long=True,
                )
            else:
                self.toast(
                    {"start": "Services started", "stop": "Services stopped"}.get(
                        kind, "Services restarted"
                    )
                )
        self.refresh()
        self._update_buttons()

    # ------------------------------------------------------------------- close
    def _on_close(self, *_args: object) -> bool:
        GLib.source_remove(self._timer)
        w, h = self.get_default_size()
        save_state(width=w, height=h)
        return False
