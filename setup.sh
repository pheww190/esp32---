#!/usr/bin/env bash
# setup.sh - flash MicroPython on the ESP32 with espflash, copy main.py, open the monitor.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

ESPFLASH_DIR="../cargo-espflash"
CHIP="esp32"
BAUD="460800"
FW_DIR="$HERE/firmware"
PAGE="https://micropython.org/download/ESP32_GENERIC/"
# Fallback if the download page cannot be scraped (release of 2026-08-24).
FW_FALLBACK="https://micropython.org/resources/firmware/ESP32_GENERIC-20260824-v1.29.0.bin"

usage() {
  cat <<'HELP'
Usage: ./setup.sh [PORT] [options]

Flashes MicroPython on an ESP32 (ESP32_GENERIC) and copies main.py.
espflash is the single binary at ../cargo-espflash (no build step).
PORT defaults to $ESPFLASH_PORT, or is asked for by espflash.

Options:
  --no-flash     skip erasing the flash and writing the firmware
  --no-copy      skip copying main.py
  --no-monitor   skip the serial monitor at the end
  -h, --help     show this help

The commands it runs (PORT is optional):

  ../cargo-espflash espflash erase-flash -c esp32 -p PORT
  ../cargo-espflash espflash write-bin -c esp32 -B 460800 0x1000 firmware/ESP32_GENERIC-20260824-v1.29.0.bin
  mpremote connect PORT fs cp main.py :
  mpremote connect PORT reset
  ../cargo-espflash espflash monitor -c esp32 -r 115200

By hand, without this script:

  curl -LO https://micropython.org/resources/firmware/ESP32_GENERIC-20260824-v1.29.0.bin
  ../cargo-espflash espflash erase-flash -c esp32 -p /dev/ttyUSB0
  ../cargo-espflash espflash write-bin -c esp32 -B 460800 0x1000 ESP32_GENERIC-20260824-v1.29.0.bin
  mpremote connect /dev/ttyUSB0 fs cp main.py :
  mpremote connect /dev/ttyUSB0 reset
  ../cargo-espflash espflash monitor -c esp32 -r 115200

  mpremote connect /dev/ttyUSB0 repl        # REPL (Ctrl-D soft reboot, Ctrl-X exit)
  mpremote connect /dev/ttyUSB0 fs ls       # list the board's files
  mpremote connect /dev/ttyUSB0 run main.py # run once, do not save
HELP
}

PORT=""
DO_FLASH=1
DO_COPY=1
DO_MONITOR=1
for arg in "$@"; do
  case "$arg" in
    --no-flash)   DO_FLASH=0 ;;
    --no-copy)    DO_COPY=0 ;;
    --no-monitor) DO_MONITOR=0 ;;
    -h|--help)    usage; exit 0 ;;
    -*)           echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
    *)            PORT="$arg" ;;
  esac
done
PORT="${PORT:-${ESPFLASH_PORT:-}}"

# 1. espflash: the single binary next to this project, no build step
if [ -z "${ESPFLASH:-}" ]; then
  if   [ -x "$ESPFLASH_DIR/espflash" ]; then ESPFLASH="$ESPFLASH_DIR/espflash"
  elif [ -f "$ESPFLASH_DIR" ] && [ -x "$ESPFLASH_DIR" ]; then ESPFLASH="$ESPFLASH_DIR"
  elif [ -x "$ESPFLASH_DIR/target/release/espflash" ]; then ESPFLASH="$ESPFLASH_DIR/target/release/espflash"
  else ESPFLASH="$(command -v espflash || true)"
  fi
fi
[ -n "$ESPFLASH" ] && [ -x "$ESPFLASH" ] || {
  echo "espflash not found: put the binary at $ESPFLASH_DIR/espflash or set ESPFLASH=/path/to/espflash" >&2
  exit 1
}

# cargo-espflash (the cargo subcommand binary) wants the word "espflash" before
# the subcommand; the standalone espflash binary does not. Probe once.
if "$ESPFLASH" espflash --help >/dev/null 2>&1; then
  EF_PREFIX=(espflash)
else
  EF_PREFIX=()
fi
ef() { "$ESPFLASH" ${EF_PREFIX[@]+"${EF_PREFIX[@]}"} "$@" ${PORT:+-p "$PORT"} -S; }

# 2. MicroPython firmware, erased and written at 0x1000
if [ "$DO_FLASH" -eq 1 ]; then
  mkdir -p "$FW_DIR"
  FW="$(ls "$FW_DIR"/ESP32_GENERIC-*.bin 2>/dev/null | head -n1 || true)"
  if [ -z "$FW" ]; then
    echo "==> looking up the latest ESP32_GENERIC firmware"
    URL="$(curl -fsSL "$PAGE" 2>/dev/null \
           | grep -oE 'https?://[^"]*ESP32_GENERIC-[0-9]+-v[0-9.]+\.bin' | head -n1 || true)"
    [ -n "$URL" ] || URL="$FW_FALLBACK"
    FW="$FW_DIR/$(basename "$URL")"
    echo "==> downloading $(basename "$URL")"
    curl -fL --retry 3 -o "$FW" "$URL"
  fi
  echo "==> erasing the flash"
  ef erase-flash -c "$CHIP"
  echo "==> writing MicroPython $(basename "$FW") at 0x1000"
  ef write-bin -c "$CHIP" -B "$BAUD" 0x1000 "$FW"
  sleep 2
fi

# 3. main.py, the only file the board needs
if [ "$DO_COPY" -eq 1 ]; then
  if command -v mpremote >/dev/null 2>&1; then
    MP=(mpremote)
  elif python3 -c "import mpremote" >/dev/null 2>&1; then
    MP=(python3 -m mpremote)
  else
    echo "==> installing mpremote"
    python3 -m pip install --user --quiet mpremote
    MP=(python3 -m mpremote)
  fi
  mp() { "${MP[@]}" ${PORT:+connect "$PORT"} "$@"; }
  echo "==> copying main.py"
  mp fs cp main.py :
  mp reset
fi

# 4. the serial log, 115200 baud
if [ "$DO_MONITOR" -eq 1 ]; then
  echo "==> serial monitor (Ctrl-C to stop)"
  ef monitor -c "$CHIP" -r 115200
fi
