from __future__ import annotations

import pytest

from launchdev.core import ConfigError, DockerDaemonError, PortConflictError, State
from launchdev.core.manager import parse_compose_ps


def states(statuses):
    return {s.name: s.state for s in statuses}


def test_parse_ps_ndjson_and_array():
    assert parse_compose_ps("") == []
    assert len(parse_compose_ps('{"Service":"a"}\n{"Service":"b"}\n')) == 2
    assert len(parse_compose_ps('[{"Service":"a"},{"Service":"b"}]')) == 2


def test_status_mapping(manager, fake, stacks):
    db = stacks / "db" / "compose.yaml"
    fake.set(db, "mysql", "running", "healthy")
    fake.set(db, "phpmyadmin", "running", "starting")
    fake.set(stacks / "web" / "compose.yaml", "web", "running", "unhealthy")
    assert states(manager.status()) == {
        "mysql": State.RUNNING,
        "pma": State.STARTING,
        "web": State.UNHEALTHY,
    }


def test_status_not_created_and_exited(manager, fake, stacks):
    fake.set(stacks / "db" / "compose.yaml", "mysql", "exited")
    st = states(manager.status())
    assert st["mysql"] is State.STOPPED and st["web"] is State.STOPPED


def test_status_one_ps_per_compose_file(manager, fake):
    manager.status()
    assert sum(1 for c in fake.calls if c[3] == "ps") == 2


def test_status_missing_compose_file_is_unknown(manager, stacks):
    (stacks / "web" / "compose.yaml").unlink()
    assert states(manager.status(["web"]))["web"] is State.UNKNOWN


def test_probe_downgrades_running_to_starting(manager, fake, stacks, monkeypatch):
    from dataclasses import replace

    from launchdev.core.models import HealthSpec

    d = manager.registry.get("web")
    manager.registry._defs["web"] = replace(d, health=HealthSpec("http", url="http://x"))
    fake.set(stacks / "web" / "compose.yaml", "web", "running", "")
    monkeypatch.setattr("launchdev.core.probe.http_responds", lambda *a, **k: False)
    assert states(manager.status(["web"]))["web"] is State.STARTING


def test_start_all_orders_and_batches(manager, fake):
    result = manager.start()
    ups = [c for c in fake.calls if c[3] == "up"]
    assert len(ups) == 2
    assert ups[0][-2:] == ["mysql", "phpmyadmin"]  # one compose call for the shared file
    assert ups[1][-1:] == ["web"]
    assert set(states(result).values()) == {State.RUNNING}


def test_start_dependency_pulled_in(manager, fake):
    manager.start(["pma"])
    up = next(c for c in fake.calls if c[3] == "up")
    assert up[-2:] == ["mysql", "phpmyadmin"]


def test_start_skips_running(manager, fake, stacks):
    for svc in ("mysql", "phpmyadmin"):
        fake.set(stacks / "db" / "compose.yaml", svc, "running", "healthy")
    manager.start()
    ups = [c for c in fake.calls if c[3] == "up"]
    assert len(ups) == 1 and ups[0][-1] == "web"


def test_start_nothing_pending(manager, fake, stacks):
    fake.set(stacks / "db" / "compose.yaml", "mysql", "running", "healthy")
    msgs: list[str] = []
    manager.start(["mysql"], progress=msgs.append)
    assert not any(c[3] == "up" for c in fake.calls)
    assert "already running" in msgs[0]


def test_start_waits_for_starting(manager, fake):
    fake.on_up = {"State": "running", "Health": "starting"}
    ticks = {"n": 0}
    real_status = manager.status

    def status(names=None):
        ticks["n"] += 1
        if ticks["n"] > 4:
            fake.on_up = {"State": "running", "Health": "healthy"}
            for rows in fake.rows.values():
                for r in rows.values():
                    r["Health"] = "healthy"
        return real_status(names)

    manager.status = status
    result = manager.start(["mysql"])
    assert states(result)["mysql"] is State.RUNNING


def test_start_wait_times_out(manager, fake):
    fake.on_up = {"State": "running", "Health": "starting"}
    t = {"v": 0.0}
    manager._clock = lambda: t.__setitem__("v", t["v"] + 1) or t["v"]
    result = manager.start(["mysql"])
    assert states(result)["mysql"] is State.STARTING


def test_start_port_conflict_blocks_before_docker(manager, fake, monkeypatch):
    monkeypatch.setattr("launchdev.core.probe.port_in_use", lambda port, *a, **k: port == 3306)
    with pytest.raises(PortConflictError) as exc:
        manager.start(["mysql"])
    assert exc.value.port == 3306
    assert not any(c[3] == "up" for c in fake.calls)


def test_start_missing_compose_file(manager, stacks):
    (stacks / "web" / "compose.yaml").unlink()
    with pytest.raises(ConfigError, match="not found"):
        manager.start(["web"])


def test_docker_down_propagates(manager, fake):
    fake.fail_with = DockerDaemonError("down")
    with pytest.raises(DockerDaemonError):
        manager.status()
    with pytest.raises(DockerDaemonError):
        manager.start()


def test_stop_reverse_order_and_state(manager, fake, stacks):
    manager.start()
    fake.calls.clear()
    result = manager.stop()
    stops = [c for c in fake.calls if c[3] == "stop"]
    assert stops[0][-1] == "web"  # reverse order: web first
    assert stops[1][-2:] == ["phpmyadmin", "mysql"]
    assert set(states(result).values()) == {State.STOPPED}


def test_stop_when_already_stopped_is_noop(manager, fake):
    msgs: list[str] = []
    manager.stop(progress=msgs.append)
    assert not any(c[3] == "stop" for c in fake.calls)
    assert "already stopped" in msgs[0]


def test_stop_single_does_not_stop_dependency(manager, fake):
    manager.start()
    manager.stop(["pma"])
    assert states(manager.status())["mysql"] is State.RUNNING


def test_restart(manager, fake):
    manager.start(["mysql"])
    fake.calls.clear()
    manager.restart(["mysql"])
    verbs = [c[3] for c in fake.calls if c[3] in ("stop", "up")]
    assert verbs == ["stop", "up"]


def test_logs_redacted_and_scoped(manager, fake):
    fake.log_text = "ready\nMYSQL_ROOT_PASSWORD=hunter2\n"
    text = manager.logs("mysql", tail=5)
    assert "ready" in text and "hunter2" not in text
    call = next(c for c in fake.calls if c[3] == "logs")
    assert call[-1] == "mysql" and "5" in call


def test_logs_all_services(manager, fake):
    manager.logs()
    assert sum(1 for c in fake.calls if c[3] == "logs") == 2


def test_stream_logs(manager, fake):
    fake.log_text = "a\nb"
    assert list(manager.stream_logs("web")) == ["a", "b"]
    assert "--follow" in fake.calls[-1]
