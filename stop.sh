#!/data/data/com.termux/files/usr/bin/bash
# Menghentikan bot dengan rapi.
SESSION=migrator
if tmux has-session -t "$SESSION" 2>/dev/null; then
  tmux send-keys -t "$SESSION" C-c
  sleep 4
  tmux kill-session -t "$SESSION" 2>/dev/null
  command -v termux-wake-unlock >/dev/null 2>&1 && termux-wake-unlock
  echo "✅ Bot dihentikan. Progres migrasi tersimpan."
else
  echo "ℹ️ Bot tidak sedang berjalan."
fi
