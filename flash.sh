#!/usr/bin/env bash
# flash.sh - erase the ESP32 and write MicroPython at 0x1000, using espflash.
#
#   ./flash.sh              # port asked for / auto-detected by espflash
#   ./flash.sh /dev/ttyUSB0
#
# espflash is the single binary at ../cargo-espflash (no build step).
# The firmware is ESP32_GENERIC-20260824-v1.29.0.bin next to this script;
# it is downloaded from micropython.org if it is not there.
set -euo pipefail
cd "$(dirname "$0")"

FW="ESP32_GENERIC-20260824-v1.29.0.bin"
URL="https://micropython.org/resources/firmware/$FW"
CHIP="esp32"
BAUD="460800"
usage() {
  cat <<'HELP'
Usage: ./flash.sh [PORT]

Erases the ESP32 and writes MicroPython (ESP32_GENERIC) at 0x1000.
espflash is the binary at ../cargo-espflash (no build step).

Commands it runs (PORT is optional):

  ../cargo-espflash espflash erase-flash -c esp32 -p PORT
  ../cargo-espflash espflash write-bin -c esp32 -B 460800 0x1000 ESP32_GENERIC-20260824-v1.29.0.bin

By hand:

  curl -LO https://micropython.org/resources/firmware/ESP32_GENERIC-20260824-v1.29.0.bin
  ../cargo-espflash espflash erase-flash -c esp32 -p /dev/ttyUSB0
  ../cargo-espflash espflash write-bin -c esp32 -B 460800 0x1000 ESP32_GENERIC-20260824-v1.29.0.bin
HELP
}

case "${1:-}" in -h|--help) usage; exit 0 ;; esac

PORT="${1:-${ESPFLASH_PORT:-}}"

# espflash: the binary next to this project, no build step
ESPFLASH="${ESPFLASH:-../cargo-espflash}"
[ -x "$ESPFLASH" ] || ESPFLASH="../cargo-espflash/espflash"
[ -x "$ESPFLASH" ] || ESPFLASH="$(command -v espflash || true)"
[ -n "$ESPFLASH" ] && [ -x "$ESPFLASH" ] || {
  echo "espflash not found: put the binary at ../cargo-espflash or set ESPFLASH=/path/to/espflash" >&2
  exit 1
}

# cargo-espflash wants the word "espflash" first; the standalone binary does not
if "$ESPFLASH" espflash --help >/dev/null 2>&1; then PREFIX=(espflash); else PREFIX=(); fi
ef() { "$ESPFLASH" ${PREFIX[@]+"${PREFIX[@]}"} "$@" ${PORT:+-p "$PORT"} -S; }

[ -f "$FW" ] || { echo "==> downloading $FW"; curl -fL --retry 3 -o "$FW" "$URL"; }

echo "==> erasing the flash"
ef erase-flash -c "$CHIP"
echo "==> writing $FW at 0x1000"
ef write-bin -c "$CHIP" -B "$BAUD" 0x1000 "$FW"
echo "done. next: ./load.py   (copy main.py)   or   ./run.sh   (copy + run)"
