# LaunchDev

Aplikasi desktop pengelola stack dev lokal untuk Ubuntu (opensource, MIT). Repo: github.com/VICKYFIRNANSYAH/LaunchDev. Status: v0.1 selesai (core + CLI + GUI GTK4/Adw). Lihat README.md.

## Konteks mesin pemilik
- Ubuntu 24.04, dual-boot Windows (RTC local, jangan diubah). Bash dengan alias dev (`dev start|stop|status`).
- Docker + Compose terpasang; stack acuan di `/opt/stacks/database-mysql-phpmyadmin` (MySQL 8 :3306, phpMyAdmin :8080)
  dan `/opt/stacks/web-php83-nginx` (web :8081, webroot `~/Projects`). Semua bind `127.0.0.1`.
- Tersedia: PHP 8.3, Composer, Node 26 + pnpm, Go 1.22, Rust 1.75 (terlalu lama untuk crate terbaru), Python 3.12 + PyGObject.
- Dockge jalan di `127.0.0.1:5001` (jangan dihapus).

## Aturan
- Jangan commit secret/password. Semua service hanya `127.0.0.1`.
- Jangan commit atau push tanpa diminta pemilik.
- Roadmap ada di `ROADMAP.md`. Kerjakan bertahap, mulai v0.1.

## Pengembangan
- Layout src: `src/launchdev/{core,gui,cli.py,services/*.toml}`. Tambah service = tambah file TOML, bukan kode.
- venv: `.venv` (dibuat dengan `--system-site-packages` agar `gi` terlihat). Tes: `.venv/bin/python -m pytest`; lint: `.venv/bin/ruff check . && .venv/bin/ruff format --check .`.
- `core` tidak boleh import GTK. Docker selalu lewat `DockerRunner` (mudah di-mock). Jangan cetak/simpan password; pakai `core/redact.py`.
- Teks UI/CLI/README berbahasa Inggris (proyek opensource); komunikasi dengan pemilik Indonesia.
