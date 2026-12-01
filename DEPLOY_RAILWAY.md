# Deploy ke Railway

Bot ini memakai long-polling, jadi **tidak perlu domain/port** — cukup satu service worker.

## 1. Siapkan token
Buat bot di [@BotFather](https://t.me/BotFather), salin token-nya.
Tambahkan bot sebagai **admin** di Channel A (asal) dan Channel B (tujuan, izin kirim pesan).

## 2. Push ke GitHub
```bash
git init && git add . && git commit -m "deploy railway"
git branch -M main
git remote add origin https://github.com/USERNAME/tg-channel-migrator.git
git push -u origin main
```
`.env` sudah di-ignore, token tidak ikut ter-upload.

## 3. Buat project di Railway
1. railway.com → **New Project → Deploy from GitHub repo** → pilih repo ini.
2. Railway otomatis membaca `railway.json` + `Dockerfile`.

## 4. Pasang Volume (WAJIB)
Filesystem Railway sementara. Tanpa Volume, database progres hilang tiap redeploy dan
migrasi yang sedang berjalan tidak bisa dilanjutkan.

Service → **Settings → Volumes → Add Volume** → Mount path: `/data`.
Bot otomatis menyimpan database di `/data/migrator.db` (lewat `RAILWAY_VOLUME_MOUNT_PATH`).

## 5. Isi Variables
Service → **Variables**:

| Variable | Wajib | Keterangan |
|---|---|---|
| `BOT_TOKEN` | ✅ | Token dari BotFather |
| `OWNER_IDS` | – | ID Telegram kamu (untuk `/stats`) |
| `ALLOWED_USERS` | – | Kosong = publik. Isi ID dipisah koma untuk bot privat |
| `BATCH_SIZE` | – | Default 10 |
| `DELAY` | – | Default 2 (detik) |
| `MAX_CONCURRENT_JOBS` | – | Default 3 |
| `RAILWAY_DEPLOYMENT_DRAINING_SECONDS` | disarankan | `15` — beri waktu bot menyimpan progres saat redeploy |

Jangan isi `DB_PATH` di Railway.

## 6. Deploy & cek
Buka tab **Deployments → Logs**, harus muncul:
```
Database: /data/migrator.db
Bot @namabot siap (v1.0.0)
```
Lalu kirim `/start` ke bot di Telegram.

## Catatan
- **Jalankan hanya 1 instance.** Dua proses dengan token sama akan bentrok (error `Conflict`). Jangan jalankan bot di Termux/PC saat Railway aktif.
- Saat redeploy, migrasi berstatus *running* otomatis dilanjutkan dari ID terakhir.
- Pesan "Volume Railway belum terpasang!" di log = langkah 4 terlewat.
- Salah isi `BOT_TOKEN` → bot berhenti dengan kode 78 dan Railway akan mencoba restart sampai 10x; perbaiki variable-nya lalu redeploy.
- Skrip `*.sh` dan `PANDUAN.md` hanya untuk Termux, tidak dipakai di Railway.
