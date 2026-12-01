#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
bash stop.sh
bash start.sh
