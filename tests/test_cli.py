from __future__ import annotations

import json
from pathlib import Path

import pytest

from launchdev import cli
from launchdev.core import Config, DockerDaemonError, ServiceManager
from launchdev.core.errors import (
    EXIT_CONFIG,
    EXIT_DOCKER,
    EXIT_ERROR,
    EXIT_NOT_RUNNING,
    EXIT_OK,
    EXIT_USAGE,
)


@pytest.fixture(autouse=True)
def patch_manager(manager, monkeypatch):
    monkeypatch.setattr(cli, "ServiceManager", lambda config: manager)
    monkeypatch.setattr(cli, "load_config", lambda path=None: Config())


def run(capsys, *args):
    code = cli.main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_no_command_prints_help(capsys):
    code, out, _ = run(capsys)
    assert code == EXIT_USAGE and "usage" in out.lower()


def test_unknown_command_is_usage_error(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["frobnicate"])
    assert exc.value.code == 2


def test_status_all_stopped_exit_3(capsys):
    code, out, _ = run(capsys, "status")
    assert code == EXIT_NOT_RUNNING
    assert "mysql" in out and "stopped" in out


def test_start_then_status_json(capsys):
    code, out, _ = run(capsys, "start", "--json")
    data = json.loads(out)
    assert code == EXIT_OK and data["ok"] is True
    assert {s["name"] for s in data["services"]} == {"mysql", "pma", "web"}
    code, out, _ = run(capsys, "--json", "status")  # global flag position works too
    assert code == EXIT_OK and json.loads(out)["ok"] is True


def test_start_text_progress(capsys):
    code, out, _ = run(capsys, "start", "mysql")
    assert code == EXIT_OK
    assert "Starting mysql" in out


def test_start_unhealthy_exit_1(capsys, fake):
    fake.on_up = {"State": "running", "Health": "unhealthy"}
    code, out, _ = run(capsys, "start", "mysql", "--json")
    assert code == EXIT_ERROR and json.loads(out)["ok"] is False


def test_stop(capsys):
    run(capsys, "start")
    code, out, _ = run(capsys, "stop")
    assert code == EXIT_OK and "stopped" in out


def test_unknown_service_exit_13(capsys):
    code, _, err = run(capsys, "start", "nope")
    assert code == EXIT_CONFIG
    assert "Unknown service" in err and "hint:" in err


def test_unknown_service_json_error(capsys):
    code, out, _ = run(capsys, "status", "nope", "--json")
    data = json.loads(out)
    assert code == EXIT_CONFIG and data["error"]["type"] == "unknown_service"


def test_docker_down_exit_10(capsys, fake):
    fake.fail_with = DockerDaemonError("The Docker daemon is not running.", hint="start it")
    code, _, err = run(capsys, "status")
    assert code == EXIT_DOCKER and "not running" in err and "hint: start it" in err


def test_logs(capsys, fake):
    fake.log_text = "hello\n"
    code, out, _ = run(capsys, "logs", "web")
    assert code == EXIT_OK and "hello" in out
    code, out, _ = run(capsys, "logs", "web", "--json")
    assert json.loads(out) == {"service": "web", "logs": "hello"}


def test_logs_follow_validation(capsys):
    with pytest.raises(SystemExit):
        cli.main(["logs", "--follow"])
    with pytest.raises(SystemExit):
        cli.main(["logs", "web", "-f", "--json"])


def test_logs_follow(capsys, fake):
    fake.log_text = "x\ny"
    code, out, _ = run(capsys, "logs", "web", "-f")
    assert code == EXIT_OK and out == "x\ny\n"


def test_list(capsys):
    code, out, _ = run(capsys, "list", "--json")
    names = [s["name"] for s in json.loads(out)["services"]]
    assert code == EXIT_OK and names == ["mysql", "pma", "web"]


def test_registry_problems_warned_on_stderr(capsys, manager):
    manager.registry.problems.append("Skipped x.toml: bad")
    _, _, err = run(capsys, "status")
    assert "warning: Skipped x.toml" in err


def test_restart(capsys):
    code, _, _ = run(capsys, "restart", "mysql")
    assert code == EXIT_OK


def test_manager_type():
    assert ServiceManager  # import sanity
    assert Path
