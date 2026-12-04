"""Scrub secrets from any text before it is shown, logged or returned as JSON."""

from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # KEY=value / key: value, where the key names a secret
    (
        re.compile(
            r"(?i)\b([A-Z0-9_.-]*(?:password|passwd|pwd|secret|token|api[_-]?key)[A-Z0-9_.-]*)"
            r"(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|\S+)"
        ),
        r"\1\2***",
    ),
    # --password=xxx / --password xxx
    (re.compile(r"(?i)(--password(?:=|\s+))\S+"), r"\1***"),
    # mysql style -pSECRET (glued, as the client requires)
    (re.compile(r"(?<![\w-])-p(?!assword)(\S+)"), "-p***"),
]


def redact(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text
