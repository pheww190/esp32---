#!/usr/bin/env python3
"""plot.py - live plot of the logger's CSV stream.

main.py prints one CSV line per sample (5 per second) on USB serial at 115200:

    ms,raw,avg,min,max,range,light,mode

Lines that are not CSV (boot text, the display rows printed when no OLED is
attached, the capture report) are skipped.

    ./plot.py                  # auto-detect the port
    ./plot.py /dev/ttyUSB0     # or name it (COM4 on Windows)
    ./plot.py /dev/ttyUSB0 --window 30 --save log.csv
    ./plot.py --file log.csv   # plot a saved log instead of a live one
    ./plot.py --demo           # synthetic data, no board
"""
import argparse
import collections
import math
import random
import time

import matplotlib.pyplot as plt

FIELDS = 8


def parse(line):
    """One CSV row -> (ms, raw, avg, min, max, range, light, mode), or None."""
    parts = line.strip().split(",")
    if len(parts) != FIELDS:
        return None
    try:
        return (int(parts[0]), int(parts[1]), float(parts[2]), int(parts[3]),
                int(parts[4]), int(parts[5]), int(parts[6]), parts[7].strip())
    except ValueError:
        return None


# ---- sources ----

def find_port():
    from serial.tools import list_ports
    ports = list(list_ports.comports())
    for p in ports:
        text = "%s %s" % (p.description or "", p.manufacturer or "")
        if any(k in text for k in ("CP210", "CH340", "CH341", "UART", "USB")):
            return p.device
    return ports[0].device if ports else None


def read_serial(port, baud):
    import serial
    ser = serial.Serial(port, baud, timeout=0.2)
    try:
        while True:
            line = ser.readline()
            if line:
                yield line.decode("utf-8", "ignore")
    finally:
        ser.close()


def demo_lines(seconds, hz=5.0):
    """Synthetic stream, same shape as the board's, for trying the plotter."""
    rnd = random.Random(1)
    buf = []
    n = 0
    while seconds is None or n < seconds * hz:
        t = n / hz
        raw = int(2300 + 600 * math.sin(t / 4.0) + rnd.gauss(0, 6))
        buf.append(raw)
        del buf[:-20]
        yield "%d,%d,%.1f,%d,%d,%d,%d,%s" % (
            int(t * 1000), raw, sum(buf) / len(buf), min(buf), max(buf),
            max(buf) - min(buf), raw * 100 // 4095, "LIVE")
        n += 1
        time.sleep(1.0 / hz)


# ---- plot ----

def make_figure():
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
    ax1.set_ylabel("ADC counts")
    ax1.set_ylim(0, 4095)
    ax2.set_ylabel("light %")
    ax2.set_ylim(0, 100)
    ax2.set_xlabel("time (s)")
    art = {
        "raw": ax1.plot([], [], lw=0.8, color="0.7", label="raw")[0],
        "min": ax1.plot([], [], lw=0.8, ls="--", color="0.5", label="min")[0],
        "max": ax1.plot([], [], lw=0.8, ls="--", color="0.5", label="max")[0],
        "avg": ax1.plot([], [], lw=1.6, color="tab:blue", label="avg")[0],
        "light": ax2.plot([], [], lw=1.2, color="tab:green", label="light %")[0],
    }
    ax1.legend(loc="upper right", ncol=4, fontsize=8)
    return fig, ax1, ax2, art


def redraw(rows, t0, window, ax1, art):
    xs = [(r[0] - t0) / 1000.0 for r in rows]
    art["raw"].set_data(xs, [r[1] for r in rows])
    art["avg"].set_data(xs, [r[2] for r in rows])
    art["min"].set_data(xs, [r[3] for r in rows])
    art["max"].set_data(xs, [r[4] for r in rows])
    art["light"].set_data(xs, [r[6] for r in rows])
    if xs:
        if window is None:
            ax1.set_xlim(xs[0], xs[-1] if xs[-1] > xs[0] else xs[0] + 1.0)
        else:
            ax1.set_xlim(max(0.0, xs[-1] - window), max(window, xs[-1]))


def run(stream, window, save=None, png=None, title=None):
    rows = collections.deque()
    fig, ax1, ax2, art = make_figure()
    if title:
        fig.suptitle(title)
    t0 = None
    out = open(save, "w") if save else None
    try:
        for line in stream:
            r = parse(line)
            if r is None:
                continue
            if t0 is None:
                t0 = r[0]
                out and out.write("ms,raw,avg,min,max,range,light,mode\n")
            rows.append(r)
            while window is not None and rows and r[0] - rows[0][0] > window * 1000:
                rows.popleft()
            if out:
                out.write("%d,%d,%.1f,%d,%d,%d,%d,%s\n" % r)
            redraw(rows, t0, window, ax1, art)
            fig.canvas.draw_idle()
            plt.pause(0.001)
    except KeyboardInterrupt:
        pass
    finally:
        if out:
            out.close()
    if png:
        fig.savefig(png, dpi=110)
        print("saved", png)
    elif rows:
        plt.show()


def main():
    ap = argparse.ArgumentParser(description="live plot of the logger's CSV stream")
    ap.add_argument("port", nargs="?", default=None,
                    help="serial port (default: auto-detect)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--window", type=float, default=None,
                    help="seconds shown (default 60 live, all for --file)")
    ap.add_argument("--save", metavar="FILE", help="also write the CSV rows to FILE")
    ap.add_argument("--file", metavar="FILE", help="plot a saved CSV file")
    ap.add_argument("--demo", action="store_true", help="synthetic data, no board")
    ap.add_argument("--seconds", type=float, default=None,
                    help="stop after this many seconds (--demo)")
    ap.add_argument("--png", metavar="FILE", help="save the figure instead of showing it")
    args = ap.parse_args()

    if args.file:
        window = args.window
        stream = open(args.file)
        title = args.file
    elif args.demo:
        window = 60.0 if args.window is None else args.window
        stream = demo_lines(args.seconds)
        title = "demo"
    else:
        try:
            import serial  # noqa: F401
        except ImportError:
            ap.error("pyserial is not installed: python3 -m pip install pyserial")
        window = 60.0 if args.window is None else args.window
        port = args.port or find_port()
        if not port:
            ap.error("no serial port found; give one: ./plot.py /dev/ttyUSB0")
        print("port %s at %d baud" % (port, args.baud))
        stream = read_serial(port, args.baud)
        title = port

    run(stream, window, save=args.save, png=args.png, title=title)


if __name__ == "__main__":
    main()
