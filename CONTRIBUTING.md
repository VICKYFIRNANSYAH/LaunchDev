# Contributing

1. `python3 -m venv --system-site-packages .venv && .venv/bin/pip install -e '.[dev]'`
   (`--system-site-packages` is needed so the venv sees the system PyGObject.)
2. Run `.venv/bin/python -m pytest` and `.venv/bin/ruff check . && .venv/bin/ruff format --check .` before opening a PR.
3. Keep `launchdev/core` free of UI imports; both the CLI and the GUI sit on top of it.
4. New service? Add a TOML definition (see README) instead of changing code. Include tests for any new core behaviour (Docker is mocked via `tests/conftest.py::FakeDocker`).
5. Never commit secrets. Services must bind to `127.0.0.1` only.

By contributing you agree your work is released under the MIT license.
