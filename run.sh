#!/usr/bin/env bash
# run.sh - copy main.py to the board and run it, streaming the USB serial log.
# The OLED (if connected) is driven by main.py itself; the log goes to USB.
#
#   ./run.sh              # port auto-detected
#   ./run.sh /dev/ttyUSB0
set -euo pipefail
cd "$(dirname "$0")"

usage() {
  cat <<'HELP'
Usage: ./run.sh [PORT]

Copies main.py to the board (load.py) and runs it, streaming the USB serial log.
The OLED, if connected, is driven by main.py itself.

Commands it runs (PORT is optional):

  mpremote connect PORT fs cp main.py :
  mpremote connect PORT run main.py

By hand:

  mpremote connect /dev/ttyUSB0 fs cp main.py :
  mpremote connect /dev/ttyUSB0 run main.py

  mpremote connect /dev/ttyUSB0 repl        # REPL (Ctrl-D reboot, Ctrl-X exit)
  mpremote connect /dev/ttyUSB0 fs ls       # files on the board
HELP
}

case "${1:-}" in -h|--help) usage; exit 0 ;; esac

PORT="${1:-${ESPFLASH_PORT:-}}"

python3 load.py ${PORT:+"$PORT"}

if command -v mpremote >/dev/null 2>&1; then
  MP=(mpremote)
else
  MP=(python3 -m mpremote)
fi

echo "==> running main.py (Ctrl-C to stop)"
"${MP[@]}" ${PORT:+connect "$PORT"} run main.py
