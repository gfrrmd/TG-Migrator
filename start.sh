#!/data/data/com.termux/files/usr/bin/bash
# Menjalankan bot di latar belakang (tmux) agar tetap hidup saat Termux ditutup.
cd "$(dirname "$0")" || exit 1
SESSION=migrator
[ -f .env ] || { echo "❌ File .env belum ada. Jalankan dulu: bash install.sh"; exit 1; }
[ -d .venv ] || { echo "❌ Belum terinstal. Jalankan dulu: bash install.sh"; exit 1; }
if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "ℹ️ Bot sudah berjalan. Lihat log: bash logs.sh"
  exit 0
fi
command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock
tmux new-session -d -s "$SESSION" "bash run_forever.sh"
sleep 2
echo "✅ Bot dijalankan di latar belakang."
echo "   Lihat log : bash logs.sh"
echo "   Hentikan  : bash stop.sh"
