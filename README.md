# Telegram Channel Migrator

Bot Telegram untuk memigrasikan Channel A → Channel B secara berurutan (awal → terbaru),
tanpa label "Forwarded from", opsi hapus caption, progres tersimpan & bisa dilanjutkan.

Mulai cepat (Termux):
```
bash install.sh
bash start.sh
```
Panduan lengkap (deploy pertama, update, troubleshooting): lihat **PANDUAN.md**.

Struktur: `main.py` (entry) · `migrator/` (config, database, engine, handlers, views, utils).
