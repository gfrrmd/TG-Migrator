#!/data/data/com.termux/files/usr/bin/bash
# Instalasi pertama kali: paket Termux, virtualenv, dependensi, dan token bot.
cd "$(dirname "$0")" || exit 1
echo "=== Instalasi Telegram Channel Migrator ==="

if command -v pkg >/dev/null 2>&1; then
  echo "[1/4] Memasang paket Termux (python, tmux, unzip)..."
  pkg update -y || true
  pkg install -y python tmux unzip || { echo "❌ Gagal memasang paket. Cek internet lalu ulangi."; exit 1; }
else
  echo "[1/4] 'pkg' tidak ditemukan (bukan Termux?) - lewati."
fi

echo "[2/4] Membuat lingkungan Python (.venv)..."
[ -d .venv ] || python -m venv .venv || { echo "❌ Gagal membuat venv."; exit 1; }
. .venv/bin/activate

echo "[3/4] Memasang dependensi..."
pip install --no-cache-dir -r requirements.txt || { echo "❌ Gagal pip install. Cek internet lalu ulangi."; exit 1; }

echo "[4/4] Konfigurasi token..."
[ -f .env ] || cp .env.example .env
if grep -q "ISI_TOKEN_BOT_DISINI" .env; then
  echo
  echo "Tempel TOKEN bot dari @BotFather lalu tekan Enter:"
  read -r TOKEN
  if [ -n "$TOKEN" ]; then
    sed -i "s|^BOT_TOKEN=.*|BOT_TOKEN=$TOKEN|" .env
    echo "✅ Token tersimpan."
  else
    echo "⚠️ Token kosong. Isi nanti dengan: nano .env"
  fi
fi

mkdir -p data logs
echo
echo "✅ Instalasi selesai. Jalankan bot dengan:  bash start.sh"
