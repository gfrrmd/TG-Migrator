#!/data/data/com.termux/files/usr/bin/bash
# Menjalankan bot dan menghidupkan ulang otomatis bila crash.
cd "$(dirname "$0")" || exit 1
. .venv/bin/activate
mkdir -p logs
while true; do
  python main.py
  code=$?
  if [ "$code" -eq 0 ] || [ "$code" -eq 78 ]; then
    echo "Bot berhenti (kode $code)."
    break
  fi
  echo "Bot berhenti tak terduga (kode $code). Mulai ulang dalam 5 detik..."
  sleep 5
done
