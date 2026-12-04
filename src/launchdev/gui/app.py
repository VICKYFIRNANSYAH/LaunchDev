"""GUI launcher: checks that PyGObject, GTK 4 and libadwaita are present, then starts the app."""

from __future__ import annotations

import sys
from collections.abc import Sequence

APT_HINT = "sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1"


def main(argv: Sequence[str] | None = None) -> int:
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw  # noqa: F401
    except (ImportError, ValueError) as exc:
        print(f"error: GTK4/libadwaita Python bindings are missing ({exc}).", file=sys.stderr)
        print(f"hint: install them with: {APT_HINT}", file=sys.stderr)
        return 1

    from .application import LaunchDevApp

    return LaunchDevApp().run(list(argv) if argv is not None else sys.argv)


if __name__ == "__main__":
    sys.exit(main())
