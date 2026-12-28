# Button-Controlled Light Intensity Logger with ADC Sampling Statistics

ESP32 (ESP32-WROOM-32 / DevKit V1) MicroPython firmware. One file: `main.py`.
It samples an LDR every 200 ms, keeps the last 20 samples as a 4-second window,
shows the current value, rolling average, minimum, maximum and range on a
128×64 SSD1306 OLED with a bar graph, prints one line a second on USB serial,
and has a single button with two gestures: short press freezes the display,
long press runs a 50-sample burst and prints its statistics.

## Wiring

| Signal | ESP32 pin | Notes |
| --- | --- | --- |
| LDR junction (GL5528 + 10 kΩ to GND) | D4 = GPIO 4 | ADC2 channel 0, 12-bit, 11 dB attenuation |
| Push button (to GND) | D18 = GPIO 18 | input, internal pull-up, active low |
| OLED SDA / SCL | D21 / D22 | I2C 400 kHz, SSD1306 at 0x3C |
| OLED VDD / GND | 3V3 / GND | module supply pins |
| Onboard LED | D2 = GPIO 2 | button indicator (already on the board) |
| Serial log | USB | UART0, 115200 baud |

All pins are on one header side: 3V3, GND, D2, D4, D18, D21, D22.
GPIO 4 is an ADC2 pin, which is fine because the firmware never enables WiFi.
`VDD` is the OLED module's supply pin; there is no separate VCC pin and no
capacitor in this build.

![schematic](schematic.png)

## Behaviour

- Every 200 ms one sample goes into the 20-sample ring buffer.
- Window statistics: last, mean, min, max, range, and the sample standard
  deviation; light % = `last * 100 // 4095`, noise = `range * 100 / 4095`.
- **Short press** (20–799 ms): toggles LIVE / FROZEN. FROZEN stops only the
  display; sampling and the serial line continue.
- **Long press** (800 ms or more): 50 conversions as fast as the loop allows,
  then the capture report. The display shows `CAPTURE` for 1.5 s and then
  returns to the mode it came from (a capture taken while FROZEN leaves the
  frozen frame back on the display).

```
=== Manual Capture ===
Samples: 50 | Time: 52 ms
Mean: 2314 | Min: 2298 | Max: 2331 | Spread: 33
Std dev: 6.6 | Noise: 0.81% FS
```

- One CSV row per sample on USB serial (5 per second), so a host can plot it
  live:

```
ms,raw,avg,min,max,range,light,mode
0,2314,2314.0,2314,2314,0,56,LIVE
200,2308,2311.0,2308,2314,6,56,LIVE
400,2310,2310.7,2308,2314,6,56,FROZEN
```

  `ms` counts from start-up, `light` is `raw * 100 // 4095`, `mode` is LIVE or
  FROZEN. The header is printed once at boot.

- **LED (D2, onboard)** — off when idle. While the button is held: steady on
  when the LDR reads dark (`raw <= 2048`), blinking (200 ms half-period) when
  the LDR sees light (`raw > 2048`).
- **OLED and serial** — both are used when both work. If the OLED is missing
  (`0x3C` does not answer `i2c.scan()`) or drops out (`OSError`), the display
  rows are printed on serial instead and the logger keeps running. If serial
  writes fail, they are skipped and the display keeps running.

## Files

```
main.py        the whole application, SSD1306 driver included
flash.sh       erase + write MicroPython with espflash (../cargo-espflash)
load.py        copy main.py to the board with mpremote
run.sh         load.py, then run main.py and stream the USB serial log
plot.py        live plot of the CSV stream (matplotlib + pyserial)
schematic.png  circuit diagram
README.md
```

## Flash, load, run

```sh
./flash.sh --help          # usage + the raw espflash commands
./flash.sh                 # erase the flash, write MicroPython at 0x1000
./load.py                  # copy main.py to the board
./run.sh                   # copy main.py, run it, USB serial log on screen
./flash.sh /dev/ttyUSB0    # any of them takes the port as an argument
```

`flash.sh` uses the `espflash` binary at `../cargo-espflash` (no build step) and
the firmware `ESP32_GENERIC-20260824-v1.29.0.bin` next to the script, downloaded
from micropython.org if missing. The raw commands:

```sh
curl -LO https://micropython.org/resources/firmware/ESP32_GENERIC-20260824-v1.29.0.bin
../cargo-espflash espflash erase-flash -c esp32 -p /dev/ttyUSB0
../cargo-espflash espflash write-bin -c esp32 -B 460800 0x1000 ESP32_GENERIC-20260824-v1.29.0.bin
mpremote connect /dev/ttyUSB0 fs cp main.py :
mpremote connect /dev/ttyUSB0 run main.py
```

`../cargo-espflash` is the cargo-espflash binary, so the word `espflash` comes
first; the standalone espflash binary takes the subcommand directly.

Useful mpremote commands:

```sh
mpremote connect /dev/ttyUSB0 repl           # REPL: Ctrl-D reboot, Ctrl-X exit
mpremote connect /dev/ttyUSB0 fs ls          # files on the board
mpremote connect /dev/ttyUSB0 fs rm main.py  # remove a file
mpremote connect /dev/ttyUSB0 reset          # reboot -> main.py starts
```

On Windows use `COM4` instead of `/dev/ttyUSB0`; with one board attached the
`connect …` part can be left out. After reset `main.py` starts on its own.

## Plot live

`plot.py` reads the CSV stream on the serial port and draws it: raw, min, max
and average counts on top, light % below.

```sh
pip install matplotlib pyserial      # once
./plot.py                            # auto-detects the port, 60 s window
./plot.py /dev/ttyUSB0               # or name the port
./plot.py /dev/ttyUSB0 --window 30 --save log.csv
./plot.py --file log.csv             # plot a saved log
./plot.py --demo                     # synthetic data, no board
```

The port must be free: close `run.sh` / the monitor first. Lines that are not
CSV (boot text, the display rows printed when no OLED is attached, the capture
report) are skipped by the plotter. `--save log.csv` writes the rows it reads
so the run can be re-plotted later with `--file`.
