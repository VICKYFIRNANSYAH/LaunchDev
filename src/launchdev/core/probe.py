"""Tiny readiness probes (TCP connect, HTTP GET) used when Docker has no healthcheck."""

from __future__ import annotations

import socket
import urllib.error
import urllib.request

from .models import BIND_HOST


def port_in_use(port: int, host: str = BIND_HOST, timeout: float = 0.5) -> bool:
    """True if something already accepts connections on ``host:port``."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def http_responds(url: str, timeout: float = 2.0) -> bool:
    """True if the server answers at all (any HTTP status counts as "up")."""
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False
