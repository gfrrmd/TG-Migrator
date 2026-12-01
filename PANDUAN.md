# 📦 Telegram Channel Migrator — Panduan Lengkap

Bot untuk memindahkan seluruh isi **Channel A → Channel B**, berurutan dari
postingan paling awal sampai terbaru (teks, foto, video, dokumen, album, polling, dll),
**tanpa tulisan "Forwarded from"**, dengan opsi hapus caption.

---

## 1. Cara kerja singkat

Bot Telegram tidak bisa "membaca riwayat" channel, jadi bot menelusuri nomor ID
postingan (1, 2, 3, …) lalu menyalinnya dalam batch kecil. ID yang sudah dihapus atau
berupa pesan sistem otomatis dilewati. Progres disimpan di database, jadi kalau bot mati
atau HP restart, migrasi **lanjut dari titik terakhir**.

---

## 2. Persiapan (sekali saja)

### A. Buat bot
1. Buka **@BotFather** → `/newbot` → ikuti petunjuk.
2. Simpan **TOKEN** (bentuknya `123456789:ABC-xxxx`). **Jangan dibagikan ke siapa pun.**

### B. Atur channel
| Channel | Yang harus dilakukan |
|---|---|
| **A (asal)** | Tambahkan bot sebagai **Admin**. Matikan *Restrict Saving Content* (Setelan Channel → Tipe Channel). |
| **B (tujuan)** | Tambahkan bot sebagai **Admin** dengan izin **Post Messages** aktif. Sebaiknya masih kosong. |

> Kamu sendiri juga harus admin di kedua channel (bot memverifikasi ini — agar bot publik
> tidak disalahgunakan orang asing).

---

## 3. DEPLOY PERTAMA KALI di Termux

> Pakai **Termux dari F-Droid** (versi Play Store sudah usang):
> https://f-droid.org/packages/com.termux/

**Langkah 1 — Izinkan akses penyimpanan** (di Termux):
```
termux-setup-storage
```
Tekan **Izinkan** pada popup.

**Langkah 2 — Taruh file ZIP di folder Download HP**, lalu salin & ekstrak:
```
pkg install -y unzip
cd ~
unzip ~/storage/downloads/tg-channel-migrator.zip
cd tg-channel-migrator
```

**Langkah 3 — Instal** (otomatis, ±2–5 menit; nanti diminta menempel token):
```
bash install.sh
```

**Langkah 4 — Jalankan:**
```
bash start.sh
```
Selesai ✅. Bot berjalan di latar belakang. Buka bot kamu di Telegram → `/start`.

**Agar bot tidak dimatikan Android:**
- Pengaturan HP → Aplikasi → Termux → Baterai → **Tidak dibatasi / Unrestricted**.
- Biarkan notifikasi Termux ("wake lock") tetap ada.
- Tetap terhubung internet.

### Perintah harian
| Perintah | Fungsi |
|---|---|
| `bash start.sh` | Jalankan bot |
| `bash stop.sh` | Hentikan bot (progres aman) |
| `bash restart.sh` | Mulai ulang |
| `bash status.sh` | Cek hidup/mati |
| `bash logs.sh` | Lihat log langsung (keluar: Ctrl+C) |

Setelah Termux dibuka lagi, masuk ke folder dengan: `cd ~/tg-channel-migrator`

---

## 4. Cara memakai bot (di Telegram)

1. `/migrasi`
2. **Channel A:** *forward postingan TERBARU* dari Channel A ke bot
   (otomatis tahu batas akhir). Alternatif: kirim link postingan / @username / ID.
3. **Channel B:** forward 1 postingan dari Channel B (atau kirim @username / ID).
   Channel B private & kosong? Kirim 1 pesan di sana, forward ke bot, lalu hapus.
4. Atur opsi di tombol:
   - 🔀 **Mode** — *Salin* (tanpa "Forwarded from", default) atau *Forward* (ada label)
   - 📝 **Caption** — Pertahankan / Hapus (hanya mode Salin)
   - ⏮ **ID awal** — default 1 (dari paling awal)
   - ⏭ **ID akhir** — otomatis dari postingan yang di-forward, atau ketik manual
5. Tekan **✅ Mulai Migrasi**. Pantau progres di pesan yang terus diperbarui.

Kontrol: `/status` `/pause` `/resume` `/stop` (atau tombol di pesan progres).

**Cara tahu ID postingan:** di link postingan, angka paling belakang. Contoh
`https://t.me/c/1234567890/10234` → ID = `10234`.

**Estimasi waktu:** ±10.000 postingan butuh beberapa jam. Kecepatan ditentukan batas
Telegram (flood limit); bot otomatis menunggu & menyesuaikan diri. Tidak perlu diawasi.

---

## 5. UPDATE DEPLOY (versi baru)

### Cara A — Otomatis (disarankan)
`.env` (token) dan `data/` (progres) **dipertahankan**; file kode lama **ditimpa/dihapus**.
```
cd ~/tg-channel-migrator
bash update.sh ~/storage/downloads/tg-channel-migrator.zip
```
(Ganti nama ZIP sesuai file baru.) Script akan: stop bot → backup `.env` & `data` ke
`~/migrator-backup-TANGGAL` → hapus kode lama → pasang kode baru → update dependensi →
jalankan bot lagi. Migrasi yang sedang berjalan **lanjut otomatis**.

### Cara B — Manual bersih (hapus total lalu pasang ulang)
```
cd ~/tg-channel-migrator && bash stop.sh
cp .env ~/env.backup
cp -r data ~/data.backup
cd ~ && rm -rf tg-channel-migrator
unzip ~/storage/downloads/tg-channel-migrator.zip
cd tg-channel-migrator
cp ~/env.backup .env
cp -r ~/data.backup data
bash install.sh
bash start.sh
```

---

## 6. Konfigurasi (`nano .env`)

| Variabel | Arti | Default |
|---|---|---|
| `BOT_TOKEN` | Token dari BotFather (wajib) | — |
| `OWNER_IDS` | ID pemilik bot (boleh banyak, pisah koma) → akses `/stats` | kosong |
| `ALLOWED_USERS` | Kosong = **publik**. Isi ID = bot privat | kosong |
| `BATCH_SIZE` | Pesan per kirim (1–100) | 10 |
| `DELAY` | Jeda antar batch (detik); naikkan bila sering flood | 2 |
| `MAX_CONCURRENT_JOBS` | Migrasi berjalan bersamaan (lainnya antre) | 3 |
| `AUTO_STOP_EMPTY` | Mode ID akhir otomatis: berhenti setelah N ID kosong berturut-turut | 300 |

Setelah mengubah `.env`: `bash restart.sh`.

**Bot publik:** biarkan `ALLOWED_USERS` kosong. Setiap pengguna hanya bisa memigrasikan
channel yang ia sendiri admin-i, dan hanya 1 migrasi aktif per pengguna.

---

## 7. Pemecahan masalah

| Masalah | Solusi |
|---|---|
| "Bot belum menjadi admin" | Jadikan bot admin di channel tersebut, lalu kirim ulang channelnya. |
| Hasil: tersalin 0 | Matikan *Restrict Saving Content* di Channel A; cek rentang ID benar. |
| "Kena batas kecepatan Telegram" | Normal. Bot menunggu otomatis. Bisa naikkan `DELAY`. |
| Bot berhenti saat layar mati | Set baterai Termux ke *Unrestricted*; pakai `bash start.sh` (bukan langsung `python`). |
| `Ada instance bot lain...` (Conflict) | Bot berjalan ganda: `bash stop.sh` lalu `bash start.sh`. |
| `pip install` gagal | Cek internet, ulangi `bash install.sh`. |
| Album terpecah | Jarang terjadi di batas batch. Naikkan `BATCH_SIZE` ke 20 agar lebih jarang. |

## 8. Batasan yang perlu diketahui
- Pesan yang sudah dihapus & pesan sistem (mis. "channel foto diganti") tidak ikut tersalin.
- Polling kuis, invoice, dan beberapa tipe khusus mungkin gagal disalin (dihitung sebagai *Gagal*).
- Waktu/tanggal posting asli tidak bisa dipertahankan (Telegram mengatur waktu kirim baru).
- Reaksi, komentar, dan jumlah views tidak ikut pindah.
- Gunakan hanya untuk channel milikmu atau yang kamu punya izin untuk memindahkannya.
