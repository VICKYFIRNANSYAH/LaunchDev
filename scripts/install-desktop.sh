#!/usr/bin/env bash
# Install the menu entry and icon for the current user (no sudo).
# Usage: scripts/install-desktop.sh [/path/to/launchdev-gui]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_ID=io.github.vickyfirnansyah.LaunchDev
EXEC="${1:-$(command -v launchdev-gui || true)}"
[ -n "$EXEC" ] || { echo "launchdev-gui not found in PATH; pass its full path as argument" >&2; exit 1; }
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
mkdir -p "$DATA/applications" "$DATA/icons/hicolor/scalable/apps"
cp "$ROOT/src/launchdev/data/icons/hicolor/scalable/apps/$APP_ID.svg" "$DATA/icons/hicolor/scalable/apps/"
sed "s|^Exec=.*|Exec=$EXEC|" "$ROOT/data/$APP_ID.desktop" > "$DATA/applications/$APP_ID.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$DATA/applications" || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f --ignore-theme-index "$DATA/icons/hicolor" || true
echo "Installed. Look for LaunchDev in your application menu."
