#!/data/data/com.termux/files/usr/bin/bash
if tmux has-session -t migrator 2>/dev/null; then echo "🟢 Bot BERJALAN"; else echo "🔴 Bot MATI (jalankan: bash start.sh)"; fi
