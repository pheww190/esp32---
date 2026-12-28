#!/usr/bin/env python3
"""load.py - copy main.py to the ESP32 (MicroPython) over USB.

    ./load.py                # one board attached: port auto-detected
    ./load.py /dev/ttyUSB0   # or give the port (COM4 on Windows)

Uses mpremote; installs it with pip if it is missing.
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "main.py")


def mpremote_cmd():
    """mpremote as a command: on PATH, as a module, or installed now."""
    if shutil.which("mpremote"):
        return ["mpremote"]
    probe = subprocess.run([sys.executable, "-m", "mpremote", "--help"],
                           capture_output=True)
    if probe.returncode == 0:
        return [sys.executable, "-m", "mpremote"]
    print("==> installing mpremote")
    subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--quiet",
                    "mpremote"], check=True)
    return [sys.executable, "-m", "mpremote"]


def main():
    ap = argparse.ArgumentParser(description="copy main.py to the board")
    ap.add_argument("port", nargs="?", default=os.environ.get("ESPFLASH_PORT"),
                    help="serial port (default: auto-detect)")
    args = ap.parse_args()

    cmd = mpremote_cmd()
    if args.port:
        cmd += ["connect", args.port]
    print("==> copying main.py", flush=True)
    subprocess.run(cmd + ["fs", "cp", MAIN, ":"], check=True)
    print("main.py copied")


if __name__ == "__main__":
    main()
