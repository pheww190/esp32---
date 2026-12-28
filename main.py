# Button-Controlled Light Intensity Logger with ADC Sampling Statistics
#
# ESP32 (ESP32-WROOM-32 / DevKit V1) MicroPython, one file: copy main.py, it
# starts on reset. Pins:
#   LDR divider (GL5528 + 10 kOhm to GND) -> D4  (GPIO 4, ADC2 channel 0)
#   Push button (to GND)                  -> D18 (GPIO 18, internal pull-up)
#   SSD1306 128x64 OLED, I2C 0x3C         -> SDA D21, SCL D22
#   Onboard LED                           -> D2  (GPIO 2)
#   Serial log                            -> USB, 115200 baud, CSV:
#                                            ms,raw,avg,min,max,range,light,mode
#
# Every 200 ms one sample goes into a 20-sample window (4 s): last, average,
# min, max, range. Short press (20-799 ms) toggles LIVE / FROZEN; long press
# (800 ms or more) takes a 50-sample burst and prints its statistics.
# While the button is held the LED is on; if the LDR also sees light it blinks.
# The OLED is optional: without it the same rows are printed on serial.

from machine import Pin, ADC, I2C
import time
from micropython import const
import framebuf

# ---- SSD1306 I2C driver (minimal, on framebuf) ----
SET_CONTRAST = const(0x81)
SET_ENTIRE_ON = const(0xA4)
SET_NORM_INV = const(0xA6)
SET_DISP = const(0xAE)
SET_MEM_ADDR = const(0x20)
SET_COL_ADDR = const(0x21)
SET_PAGE_ADDR = const(0x22)
SET_DISP_START_LINE = const(0x40)
SET_SEG_REMAP = const(0xA0)
SET_MUX_RATIO = const(0xA8)
SET_COM_OUT_DIR = const(0xC0)
SET_DISP_OFFSET = const(0xD3)
SET_COM_PIN_CFG = const(0xDA)
SET_DISP_CLK_DIV = const(0xD5)
SET_PRECHARGE = const(0xD9)
SET_VCOM_DESEL = const(0xDB)
SET_CHARGE_PUMP = const(0x8D)


class SSD1306(framebuf.FrameBuffer):
    def __init__(self, width, height, external_vcc):
        self.width = width
        self.height = height
        self.external_vcc = external_vcc
        self.pages = self.height // 8
        self.buffer = bytearray(self.pages * self.width)
        super().__init__(self.buffer, self.width, self.height, framebuf.MONO_VLSB)
        self.init_display()

    def init_display(self):
        for cmd in (
            SET_DISP | 0x00,            # off
            SET_MEM_ADDR, 0x00,         # horizontal addressing
            SET_DISP_START_LINE | 0x00,
            SET_SEG_REMAP | 0x01,       # column addr 127 mapped to SEG0
            SET_MUX_RATIO, self.height - 1,
            SET_COM_OUT_DIR | 0x08,     # scan from COM[N] to COM0
            SET_DISP_OFFSET, 0x00,
            SET_COM_PIN_CFG, 0x02 if self.height == 32 else 0x12,
            SET_DISP_CLK_DIV, 0x80,
            SET_PRECHARGE, 0x22 if self.external_vcc else 0xF1,
            SET_VCOM_DESEL, 0x30,       # 0.83 * Vcc
            SET_CONTRAST, 0xFF,         # maximum
            SET_ENTIRE_ON,              # output follows RAM contents
            SET_NORM_INV,               # not inverted
            SET_CHARGE_PUMP, 0x10 if self.external_vcc else 0x14,
            SET_DISP | 0x01,            # on
        ):
            self.write_cmd(cmd)
        self.fill(0)
        self.show()

    def show(self):
        x0 = 0
        x1 = self.width - 1
        if self.width == 64:            # 64-pixel panels are shifted by 32
            x0 += 32
            x1 += 32
        self.write_cmd(SET_COL_ADDR)
        self.write_cmd(x0)
        self.write_cmd(x1)
        self.write_cmd(SET_PAGE_ADDR)
        self.write_cmd(0)
        self.write_cmd(self.pages - 1)
        self.write_data(self.buffer)


class SSD1306_I2C(SSD1306):
    def __init__(self, width, height, i2c, addr=0x3C, external_vcc=False):
        self.i2c = i2c
        self.addr = addr
        self.temp = bytearray(2)
        self.write_list = [b"\x40", None]   # data writes: Co=0, D/C#=1
        super().__init__(width, height, external_vcc)

    def write_cmd(self, cmd):
        self.temp[0] = 0x80                 # Co=1, D/C#=0
        self.temp[1] = cmd
        self.i2c.writeto(self.addr, self.temp)

    def write_data(self, buf):
        self.write_list[1] = buf
        self.i2c.writevto(self.addr, self.write_list)


# ---- hardware ----
adc = ADC(Pin(4))               # D4 = GPIO 4, ADC2 channel 0 (WiFi unused)
adc.atten(ADC.ATTN_11DB)        # full scale about 3.1 V
adc.width(ADC.WIDTH_12BIT)      # 0 to 4095, 0.76 mV per count
button = Pin(18, Pin.IN, Pin.PULL_UP)   # D18, active low
led = Pin(2, Pin.OUT)                   # D2, onboard LED
i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400_000)

oled = None
try:
    if 0x3C in i2c.scan():
        oled = SSD1306_I2C(128, 64, i2c)
except Exception:
    oled = None

TICK_MS, LONG_MS, DEBOUNCE_MS = 200, 800, 20
WINDOW, BURST = 20, 50
LIGHT_ON = 2048                 # raw count above half scale = light on
BLINK_MS = 200                  # LED blink half-period while button + light
buffer, mode = [], "LIVE"


def say(text):
    """Serial output; if USB is gone, skip it and carry on."""
    try:
        print(text)
    except Exception:
        pass


if oled is None:
    say("OLED not found at 0x3C - serial only")


def statistics(values):
    n = len(values)
    mean = sum(values) / n
    lo, hi = min(values), max(values)
    var = sum((v - mean) ** 2 for v in values) / (n - 1) if n > 1 else 0
    return {"n": n, "last": values[-1], "mean": mean, "min": lo,
            "max": hi, "range": hi - lo, "sd": var ** 0.5}


def sample():
    buffer.append(adc.read())
    if len(buffer) > WINDOW:
        buffer[:] = buffer[-WINDOW:]    # keep the newest twenty
    return statistics(buffer)


def button_event():
    if button.value():                  # not pressed
        led.value(0)
        return None
    t0 = time.ticks_ms()
    while not button.value():           # still held
        held = time.ticks_diff(time.ticks_ms(), t0)
        if adc.read() > LIGHT_ON:       # light on: blink
            led.value(1 - ((held // BLINK_MS) & 1))
        else:                           # dark: steady on
            led.value(1)
        if held >= LONG_MS:
            while not button.value():   # wait for release
                time.sleep_ms(10)
            led.value(0)
            return "LONG"
        time.sleep_ms(10)
    led.value(0)
    if time.ticks_diff(time.ticks_ms(), t0) >= DEBOUNCE_MS:
        return "SHORT"
    return None


def capture():
    burst = []
    t0 = time.ticks_ms()
    for _ in range(BURST):
        burst.append(adc.read())        # no delay: as fast as possible
    ms = time.ticks_diff(time.ticks_ms(), t0)
    s = statistics(burst)
    say("=== Manual Capture ===")
    say("Samples: %d | Time: %d ms" % (s["n"], ms))
    say("Mean: %d | Min: %d | Max: %d | Spread: %d"
        % (s["mean"], s["min"], s["max"], s["range"]))
    say("Std dev: %.1f | Noise: %.2f%% FS"
        % (s["sd"], s["range"] * 100 / 4095))
    return s


def draw(s, label):
    global oled
    pct = s["last"] * 100 // 4095
    if oled is None:                    # no display: same rows on serial
        say(label)
        say("Raw %4d" % s["last"])
        say("Avg %4d" % s["mean"])
        say("Min %4d Max %4d" % (s["min"], s["max"]))
        say("Range %3d %3d%%" % (s["range"], pct))
        return
    try:
        oled.fill(0)
        oled.text(label, 0, 0)
        oled.text("Raw %4d" % s["last"], 0, 14)
        oled.text("Avg %4d" % s["mean"], 0, 24)
        oled.text("Min %4d Max %4d" % (s["min"], s["max"]), 0, 34)
        oled.text("Range %3d %3d%%" % (s["range"], pct), 0, 44)
        oled.fill_rect(0, 56, 128, 7, 0)                # clear the bar
        oled.fill_rect(0, 56, pct * 128 // 100, 7, 1)   # draw it again
        oled.show()
    except OSError:
        oled = None
        say("OLED lost - serial only")


frozen = None                       # frame kept on screen while FROZEN
t0 = time.ticks_ms()
say("ms,raw,avg,min,max,range,light,mode")

while True:
    s = sample()
    event = button_event()
    if event == "SHORT":
        mode = "FROZEN" if mode == "LIVE" else "LIVE"
        if mode == "FROZEN":
            frozen = s              # snapshot that stays on the display
    elif event == "LONG":
        capture()
        draw(s, "CAPTURE")          # display: CAPTURE for 1.5 s
        time.sleep_ms(1500)
        if mode == "FROZEN" and frozen is not None:
            draw(frozen, "FROZEN")  # back to the frozen frame
    if mode == "LIVE":
        draw(s, mode)
    # one CSV row per sample: ms,raw,avg,min,max,range,light,mode
    say("%d,%d,%.1f,%d,%d,%d,%d,%s"
        % (time.ticks_diff(time.ticks_ms(), t0), s["last"], s["mean"],
           s["min"], s["max"], s["range"], s["last"] * 100 // 4095, mode))
    time.sleep_ms(TICK_MS)
