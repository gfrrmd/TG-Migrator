#!/data/data/com.termux/files/usr/bin/bash
# Lihat log langsung. Keluar dengan Ctrl+C (bot tetap berjalan).
cd "$(dirname "$0")" || exit 1
mkdir -p logs; touch logs/bot.log
tail -n 40 -f logs/bot.log
