from __future__ import annotations

import json
from pathlib import Path

import pytest

from launchdev.core import ConfigError, load_config
from launchdev.core.desktop import _terminal_argv
from launchdev.core.docker import CommandResult
from launchdev.core.inventory import Inventory, take_snapshot
from launchdev.core.projects import project_url, scan_projects


class Runner:
    def __init__(self, outputs: dict[str, str]) -> None:
        self.outputs = outputs
        self.calls: list[list[str]] = []

    def run(self, args, timeout=None):
        self.calls.append(list(args))
        return CommandResult(tuple(args), 0, self.outputs.get(args[0], ""), "")

    def stream(self, args):
        yield from ()


def nd(*rows):
    return "\n".join(json.dumps(r) for r in rows)


def test_containers_sorted_running_first_and_project_label():
    out = nd(
        {"ID": "a", "Names": "zeta", "Image": "i", "State": "exited", "Status": "E", "Labels": ""},
        {
            "ID": "b", "Names": "alpha", "Image": "i", "State": "running", "Status": "Up",
            "Ports": "127.0.0.1:1->1/tcp", "Labels": "x=y,com.docker.compose.project=stack",
        },
    )  # fmt: skip
    cs = Inventory(Runner({"ps": out})).containers()
    assert [c.name for c in cs] == ["alpha", "zeta"]
    assert cs[0].running and cs[0].project == "stack"


def test_images_and_volumes():
    inv = Inventory(
        Runner(
            {
                "images": nd(
                    {"ID": "1", "Repository": "php", "Tag": "8", "Size": "1GB", "CreatedSince": "x"}
                ),
                "volume": nd({"Name": "b", "Driver": "local"}, {"Name": "a", "Driver": "local"}),
            }
        )
    )
    assert inv.images()[0].name == "php:8"
    assert [v.name for v in inv.volumes()] == ["a", "b"]


def test_container_action_validation():
    runner = Runner({})
    inv = Inventory(runner)
    inv.container_action("abc_1", "restart")
    assert runner.calls == [["restart", "abc_1"]]
    for bad_action in ("rm", "kill", "prune"):
        with pytest.raises(ConfigError):
            inv.container_action("abc", bad_action)
    for bad_id in ("--force", "a b", "", "-v"):
        with pytest.raises(ConfigError):
            inv.container_action(bad_id, "stop")


def test_container_logs_redacted_and_validated():
    inv = Inventory(Runner({"logs": "ok\nPASSWORD=hunter2"}))
    text = inv.container_logs("abc")
    assert "hunter2" not in text and "ok" in text
    with pytest.raises(ConfigError):
        inv.container_logs("--x")


def test_take_snapshot(manager):
    inv = Inventory(Runner({}))
    snap = take_snapshot(manager, inv)
    assert len(snap.statuses) == 3 and snap.containers == [] and snap.images == []


def test_scan_projects(tmp_path: Path):
    (tmp_path / "blog").mkdir()
    (tmp_path / "blog" / "composer.json").write_text("{}")
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "artisan").write_text("")
    (tmp_path / "group" / "inner").mkdir(parents=True)
    (tmp_path / "group" / "inner" / "index.html").write_text("")
    (tmp_path / "work" / "secret").mkdir(parents=True)
    (tmp_path / "work" / "secret" / "package.json").write_text("{}")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / ".git").mkdir()
    (tmp_path / "empty").mkdir()
    (tmp_path / "file.txt").write_text("x")

    found = scan_projects(tmp_path, exclude=["work"])
    assert [(p.rel, p.kind) for p in found] == [
        ("blog", "PHP · Composer"),
        ("group/inner", "Static site"),
        ("shop", "Laravel"),
    ]
    assert "work/secret" in [p.rel for p in scan_projects(tmp_path)]
    assert scan_projects(tmp_path / "missing") == []


def test_project_url_quotes(tmp_path: Path):
    (tmp_path / "my app").mkdir()
    (tmp_path / "my app" / "index.php").write_text("")
    (p,) = scan_projects(tmp_path)
    assert project_url("http://127.0.0.1:8081/", p) == "http://127.0.0.1:8081/my%20app/"


def test_terminal_argv_variants(tmp_path: Path):
    cmd = ["docker", "exec", "x"]
    assert _terminal_argv("/usr/bin/gnome-terminal", cmd, tmp_path) == [
        "/usr/bin/gnome-terminal", f"--working-directory={tmp_path}", "--", *cmd,
    ]  # fmt: skip
    assert _terminal_argv("/usr/bin/gnome-terminal", [], None) == ["/usr/bin/gnome-terminal"]
    assert _terminal_argv("/usr/bin/xterm", cmd, None) == ["/usr/bin/xterm", "-e", *cmd]
    assert _terminal_argv("/usr/bin/konsole", cmd, tmp_path)[1:3] == ["--workdir", str(tmp_path)]


def test_exec_command(manager):
    argv = manager.exec_command("mysql")
    assert argv[:2] == ["docker", "compose"] and "exec" in argv and argv[-2] == "-c"
    assert "bash" in argv[-1]
    with pytest.raises(ConfigError):
        manager.exec_command("web", client=True)  # no client_command defined


def test_builtin_mysql_client_uses_container_env_not_secret():
    from launchdev.core import Config, ServiceRegistry

    d = ServiceRegistry.load(Config(services_dir=Path("/nonexistent"))).get("mysql")
    assert "$MYSQL_ROOT_PASSWORD" in d.client_command  # expanded inside the container
    assert 'root"' not in d.client_command


def test_config_projects_keys(tmp_path: Path):
    f = tmp_path / "c.toml"
    f.write_text('projects_dir = "~/code"\nprojects_exclude = ["work", "tmp"]\n')
    cfg = load_config(f)
    assert cfg.projects_dir == Path("~/code").expanduser()
    assert cfg.projects_exclude == ("work", "tmp")
    f.write_text("projects_exclude = 3\n")
    with pytest.raises(ConfigError):
        load_config(f)
