from __future__ import annotations

import subprocess

import pytest

from launchdev.core.docker import DockerRunner, classify_failure
from launchdev.core.errors import (
    CommandFailedError,
    CommandTimeoutError,
    DockerDaemonError,
    DockerNotFoundError,
    DockerPermissionError,
    PortConflictError,
)
from launchdev.core.redact import redact


def test_redact_variants():
    assert "hunter2" not in redact("MYSQL_ROOT_PASSWORD=hunter2 ok")
    assert "hunter2" not in redact("PMA_PASSWORD: hunter2")
    assert "hunter2" not in redact("mysqladmin ping -uroot -phunter2")
    assert "hunter2" not in redact("--password hunter2")
    assert "hunter2" not in redact('token = "hunter2"')
    assert redact("nothing secret here") == "nothing secret here"


def test_classify_daemon_down():
    err = classify_failure("Cannot connect to the Docker daemon at unix:///var/run/docker.sock.")
    assert isinstance(err, DockerDaemonError)
    assert err.hint


def test_classify_permission():
    err = classify_failure(
        "permission denied while trying to connect to the Docker daemon socket at "
        "unix:///var/run/docker.sock"
    )
    assert isinstance(err, DockerPermissionError)


def test_classify_port_conflict():
    err = classify_failure(
        "Error response from daemon: Bind for 127.0.0.1:3306 failed: port is already allocated"
    )
    assert isinstance(err, PortConflictError)
    assert err.port == 3306


def test_classify_generic_redacts():
    err = classify_failure("boom MYSQL_ROOT_PASSWORD=hunter2", ["compose", "up"])
    assert isinstance(err, CommandFailedError)
    assert "hunter2" not in err.message
    assert "hunter2" not in (err.hint or "")


def _patch_run(monkeypatch, result=None, exc=None):
    monkeypatch.setattr("shutil.which", lambda _b: "/usr/bin/docker")

    def fake_run(*_a, **_k):
        if exc:
            raise exc
        return result

    monkeypatch.setattr(subprocess, "run", fake_run)


def test_runner_success(monkeypatch):
    _patch_run(monkeypatch, subprocess.CompletedProcess([], 0, "out", ""))
    assert DockerRunner().run(["ps"]).stdout == "out"


def test_runner_not_installed(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _b: None)
    with pytest.raises(DockerNotFoundError):
        DockerRunner().run(["ps"])


def test_runner_timeout(monkeypatch):
    _patch_run(monkeypatch, exc=subprocess.TimeoutExpired("docker", 1))
    with pytest.raises(CommandTimeoutError):
        DockerRunner().run(["compose", "up"], timeout=1)


def test_runner_nonzero_maps_error(monkeypatch):
    _patch_run(
        monkeypatch, subprocess.CompletedProcess([], 1, "", "Cannot connect to the Docker daemon")
    )
    with pytest.raises(DockerDaemonError):
        DockerRunner().run(["ps"])
