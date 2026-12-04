from __future__ import annotations

from pathlib import Path

import pytest

from launchdev.core import Config, ConfigError, ServiceRegistry, UnknownServiceError, load_config
from launchdev.core.registry import parse_definition


def test_builtin_definitions_load():
    reg = ServiceRegistry.load(Config(services_dir=Path("/nonexistent")))
    assert reg.names == ["mysql", "phpmyadmin", "web"]
    assert reg.problems == []
    assert reg.get("phpmyadmin").depends_on == ("mysql",)
    assert reg.get("web").url == "http://127.0.0.1:8081"


def test_user_definition_added_and_overrides(tmp_path: Path):
    (tmp_path / "redis.toml").write_text(
        'name="redis"\ncompose_file="/x/compose.yaml"\nports=[6379]\n[health]\ntype=\'tcp\'\n'
    )
    (tmp_path / "web.toml").write_text('name="web"\ncompose_file="/other.yaml"\nports=[9000]\n')
    reg = ServiceRegistry.load(Config(services_dir=tmp_path))
    assert "redis" in reg
    assert reg.get("redis").health.port == 6379
    assert reg.get("web").compose_file == "/other.yaml"


def test_bad_user_files_are_skipped_with_problem(tmp_path: Path):
    (tmp_path / "broken.toml").write_text("name = ")
    (tmp_path / "bad.toml").write_text('name="Bad Name"\ncompose_file="x"\n')
    reg = ServiceRegistry.load(Config(services_dir=tmp_path))
    assert reg.names == ["mysql", "phpmyadmin", "web"]
    assert len(reg.problems) == 2


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"name": "a"},
        {"name": "a", "compose_file": "x", "ports": [0]},
        {"name": "a", "compose_file": "x", "ports": ["80"]},
        {"name": "a", "compose_file": "x", "url": "ftp://x"},
        {"name": "a", "compose_file": "x", "bogus": 1},
        {"name": "a", "compose_file": "x", "health": {"type": "tcp"}},
        {"name": "a", "compose_file": "x", "health": {"type": "http"}},
        {"name": "a", "compose_file": "x", "health": {"type": "nope"}},
    ],
)
def test_invalid_definitions_rejected(data):
    with pytest.raises(ConfigError):
        parse_definition(data)


def test_resolve_orders_dependencies(registry):
    assert [d.name for d in registry.resolve(["pma"])] == ["mysql", "pma"]
    assert [d.name for d in registry.resolve(["pma"], with_deps=False)] == ["pma"]
    assert [d.name for d in registry.resolve()] == ["mysql", "pma", "web"]


def test_resolve_unknown_and_cycle():
    reg = ServiceRegistry(
        [
            parse_definition({"name": "a", "compose_file": "x", "depends_on": ["b"]}),
            parse_definition({"name": "b", "compose_file": "x", "depends_on": ["a"]}),
            parse_definition({"name": "c", "compose_file": "x", "depends_on": ["zzz"]}),
        ]
    )
    with pytest.raises(UnknownServiceError):
        reg.get("nope")
    with pytest.raises(ConfigError, match="cycle"):
        reg.resolve(["a"])
    with pytest.raises(ConfigError, match="unknown service"):
        reg.resolve(["c"])


def test_config_defaults_when_missing(tmp_path: Path):
    cfg = load_config(tmp_path / "nope.toml")
    assert cfg.stacks_dir == Path("/opt/stacks")


def test_config_overrides(tmp_path: Path):
    f = tmp_path / "config.toml"
    f.write_text('stacks_dir = "~/stacks"\nstart_timeout = 10\npoll_interval = 5\n')
    cfg = load_config(f)
    assert cfg.stacks_dir == Path("~/stacks").expanduser()
    assert cfg.start_timeout == 10.0
    assert cfg.poll_interval == 5


@pytest.mark.parametrize(
    "text",
    ["bogus = 1", "start_timeout = -1", "poll_interval = 0", "stacks_dir = 3", "not toml ["],
)
def test_config_invalid(tmp_path: Path, text: str):
    f = tmp_path / "config.toml"
    f.write_text(text)
    with pytest.raises(ConfigError):
        load_config(f)


def test_config_env_path(tmp_path: Path, monkeypatch):
    f = tmp_path / "c.toml"
    f.write_text("poll_interval = 9\n")
    monkeypatch.setenv("LAUNCHDEV_CONFIG", str(f))
    assert load_config().poll_interval == 9
