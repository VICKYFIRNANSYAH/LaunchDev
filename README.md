# LaunchDev

A [Laragon](https://laragon.org)-style local development stack for Ubuntu/Linux. One click (or one command)
starts **MySQL 8**, a **PHP 8.3 + nginx** web server and **phpMyAdmin** through Docker Compose.
Everything binds to `127.0.0.1` only. MIT licensed.

<p align="center"><img src="docs/logo.svg" alt="LaunchDev" width="360"></p>

![Screenshot placeholder](docs/screenshot.png)

## Requirements

- Ubuntu 24.04 (or similar), Python ≥ 3.11
- Docker Engine with the compose plugin, your user in the `docker` group
- For the GUI: `sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1` (libadwaita ≥ 1.5)
- Compose stacks, by default under `/opt/stacks` (`database-mysql-phpmyadmin`, `web-php83-nginx`)

The core and CLI have **no Python dependencies**.

## Install

```bash
pipx install --system-site-packages .      # or: pip install --user --break-system-packages .
scripts/install-desktop.sh                 # optional: menu entry + icon (no sudo)
```

For development:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e '.[dev]'
```

## Usage

```bash
launchdev start [service ...]      # start (dependencies first), waits until healthy
launchdev stop [service ...]       # docker compose stop; containers and volumes are kept
launchdev restart [service ...]
launchdev status [service ...]
launchdev logs [service] [-n 100] [-f]
launchdev list                     # show service definitions
launchdev gui                      # or: launchdev-gui
```

Add `--json` to any command for machine-readable output. Exit codes:

| Code | Meaning |
|-----:|---------|
| 0 | success |
| 1 | failure (e.g. a service did not become healthy) |
| 2 | usage error |
| 3 | `status`: at least one service is not running |
| 10 | Docker missing or daemon not running |
| 11 | permission denied talking to Docker |
| 12 | port already in use |
| 13 | configuration / unknown service |
| 14 | command timed out |

### GUI

A Docker-Desktop-style window with a collapsible sidebar (it folds away on narrow windows):

| Page | What it does |
|------|--------------|
| **Services** | Summary hero, stat tiles, Start All / Stop All, a card per service (status, ports, open in browser, start/stop, ⋮ menu: restart, shell, MySQL client, logs) |
| **Projects** | Scans your projects folder (Laravel, WordPress, PHP, Node, static, git…); open site, VS Code, terminal or folder |
| **Containers** | Every Docker container with start / stop / restart and logs |
| **Images / Volumes** | Read-only inventory with copy buttons (nothing is ever deleted) |
| **Logs** | Activity log, service logs and any container's logs; filter, follow, copy |
| **Tools** | Quick links, terminals inside containers, folders, config editor, copy addresses |
| **Settings** | Light/dark/system theme, effective configuration, about |

Docker calls run in background threads and status refreshes every few seconds. Shortcuts: `F5` refresh,
`Ctrl+Enter` start all, `Ctrl+Shift+Enter` stop all, `Ctrl+L` logs, `Ctrl+Q` quit.

## Configuration

Optional `~/.config/launchdev/config.toml` (override the path with `LAUNCHDEV_CONFIG` or `--config`):

```toml
stacks_dir = "/opt/stacks"                    # base for relative compose_file paths
services_dir = "~/.config/launchdev/services.d"  # your own service definitions
projects_dir = "~/Projects"                  # scanned by the Projects page
projects_exclude = []                         # folder names to skip, e.g. ["work"]
docker_bin = "docker"
query_timeout = 30      # seconds: ps / logs
start_timeout = 300     # seconds: compose up -d
stop_timeout = 120
wait_timeout = 90       # how long `start` waits for "starting" services
poll_interval = 3       # GUI refresh seconds
```

LaunchDev never reads or stores passwords: credentials live in your compose files / `.env`, and
secret-looking values are redacted from error messages and logs.

## Adding a service

Drop one TOML file in `~/.config/launchdev/services.d/` (same `name` as a built-in overrides it). No code changes:

```toml
# ~/.config/launchdev/services.d/redis.toml
name = "redis"                       # lowercase, digits, - _
title = "Redis"
description = "In-memory cache"
icon = "drive-harddisk-symbolic"     # any symbolic icon name
order = 40                           # display / start order
compose_file = "redis/compose.yaml"  # relative to stacks_dir, or absolute
compose_service = "redis"            # service name inside the compose file (default: name)
ports = [6379]                       # host ports, used for conflict checks and display
url = "http://127.0.0.1:6379"        # optional: enables the "open" button
depends_on = ["mysql"]               # optional
client_command = "redis-cli"         # optional: adds a client entry; runs INSIDE the container,
client_label = "Redis CLI"           #   so $ENV vars from the compose file expand there
shell_command = ""                   # optional: override the "Open shell" command

[health]                             # optional extra probe, only used if the container
type = "tcp"                         # has no Docker healthcheck: docker (default) | tcp | http
```

Invalid files are skipped with a warning; the rest keep working.

## Development

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

Layout: `src/launchdev/core` (service model, registry, Docker/Compose runner, manager), `cli.py`,
`gui/` (GTK4/libadwaita), `services/*.toml` (built-in definitions). See [CONTRIBUTING.md](CONTRIBUTING.md) and [ROADMAP.md](ROADMAP.md).

## License

MIT © VICKYFIRNANSYAH
