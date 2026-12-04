# LaunchDev — Roadmap

Alternatif Laragon untuk Ubuntu/Linux: satu aplikasi, tombol **Start** menyalakan MySQL, web server, dan phpMyAdmin.

## Keputusan awal (bisa diubah)
- **Backend:** Docker Compose. Stack sudah ada di `/opt/stacks/`
  (`database-mysql-phpmyadmin`, `web-php83-nginx`), perintah CLI `dev start|stop|status` di `~/.local/bin/dev` jadi acuan perilaku.
- **UI (usulan):** Python 3 + GTK4/libadwaita (PyGObject, `gi` sudah terpasang). Ringan dan native.
  Alternatif: Tauri/Electron bila ingin web UI.
- **Distribusi:** `.deb` (nanti), lisensi MIT.
- **Prinsip:** semua service hanya bind ke `127.0.0.1`; tidak menyimpan password di repo.

## Tahap
- [x] **v0.1** — CLI `launchdev start|stop|status` + jendela kecil dengan tombol Start/Stop (MySQL, web, phpMyAdmin).
- [ ] **v0.2** — Daftar proyek dari `~/Projects` (klik: buka di browser / VS Code / terminal). *Sebagian sudah ada di v0.1+: halaman Projects.*
- [ ] **v0.3** — Domain otomatis `proyek.test`, pilihan versi PHP, tampilan log.
- [ ] **v0.4** — Ikon tray, autostart opsional, pengaturan port, kesehatan service.
- [ ] **v1.0** — Paket `.deb`, dokumentasi, rilis publik.

## Status v0.1 (selesai)
Paket `src/launchdev`: `core` (definisi service TOML, runner Docker, manager), CLI `launchdev`, GUI GTK4/libadwaita
(`launchdev-gui`) bergaya Docker Desktop (sidebar: Services, Projects, Containers, Images, Volumes, Logs, Tools, Settings), logo, tes pytest + ruff. Dokumentasi di `README.md`.

## Cara mulai sesi berikutnya
Baca `CLAUDE.md`, lalu kerjakan **v0.1**. Lanjut ke **v0.2**; logika baru taruh di `launchdev/core`, UI tipis di atasnya.
