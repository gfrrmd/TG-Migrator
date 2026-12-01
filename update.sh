#!/data/data/com.termux/files/usr/bin/bash
# Update bot dari ZIP versi baru. Aman: .env (token) dan data/ (progres) TIDAK dihapus.
# Pemakaian:  bash update.sh /path/ke/tg-channel-migrator-baru.zip
main() {
  ZIP="$1"
  APP_DIR="$(cd "$(dirname "$0")" && pwd)"
  if [ -z "$ZIP" ] || [ ! -f "$ZIP" ]; then
    echo "❌ File ZIP tidak ditemukan."
    echo "   Pemakaian: bash update.sh ~/storage/downloads/tg-channel-migrator.zip"
    return 1
  fi
  command -v unzip >/dev/null 2>&1 || pkg install -y unzip || return 1

  echo "[1/6] Menghentikan bot..."
  bash "$APP_DIR/stop.sh"

  echo "[2/6] Backup .env dan data..."
  BACKUP="$HOME/migrator-backup-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$BACKUP"
  cp -a "$APP_DIR/.env" "$BACKUP/" 2>/dev/null
  cp -a "$APP_DIR/data" "$BACKUP/" 2>/dev/null
  echo "      Backup: $BACKUP"

  echo "[3/6] Membuka ZIP baru..."
  TMP="$(mktemp -d)"
  unzip -q -o "$ZIP" -d "$TMP" || { echo "❌ ZIP rusak."; return 1; }
  NEWMAIN="$(find "$TMP" -maxdepth 3 -name main.py | head -n 1)"
  if [ -z "$NEWMAIN" ]; then echo "❌ ZIP ini bukan paket bot yang benar."; rm -rf "$TMP"; return 1; fi
  SRC="$(dirname "$NEWMAIN")"

  echo "[4/6] Menimpa file lama (kecuali .env, data, logs, .venv)..."
  find "$APP_DIR" -mindepth 1 -maxdepth 1 ! -name .env ! -name data ! -name logs ! -name .venv -exec rm -rf {} +
  cp -a "$SRC"/. "$APP_DIR"/
  rm -rf "$TMP"

  echo "[5/6] Memperbarui dependensi..."
  [ -d "$APP_DIR/.venv" ] || python -m venv "$APP_DIR/.venv"
  . "$APP_DIR/.venv/bin/activate"
  pip install --no-cache-dir -U -r "$APP_DIR/requirements.txt" || { echo "❌ pip gagal."; return 1; }

  echo "[6/6] Menjalankan bot..."
  bash "$APP_DIR/start.sh"
  echo "✅ Update selesai. Migrasi yang sempat berjalan akan lanjut otomatis."
}
main "$@"; exit $?
