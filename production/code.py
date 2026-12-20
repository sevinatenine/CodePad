import time

import adafruit_displayio_ssd1306
import board
import busio
import displayio
import i2cdisplaybus
import keypad
import rotaryio
import usb_hid
from adafruit_bitmap_font import bitmap_font
from adafruit_display_text import label
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode
from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keycode import Keycode

kbd = Keyboard(usb_hid.devices)
cc = ConsumerControl(usb_hid.devices)
MOD = Keycode.COMMAND  # Use Keycode.CONTROL on Windows/Linux

displayio.release_displays()
i2c = busio.I2C(scl=board.D5, sda=board.D4)

# Might be 0x3D but I will need to test on hardware
bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=0x3C)
display = adafruit_displayio_ssd1306.SSD1306(bus, width=128, height=32, rotation=180)

# ---- Layout (tune X0 / W if it's off-center or clipped) ----
X0 = 16          # left edge of usable area
W = 112          # usable width (center = X0 + W/2 = 72, matching your old offset)
CW = W // 3      # cell width
TITLE_Y = 4      # center of title row
ROW_Y = (15, 26) # center of each key row
WHITE, BLACK = 0xFFFFFF, 0x000000

font = bitmap_font.load_font("/fonts/tom-thumb.bdf")

group = displayio.Group()

# Grid lines drawn into a bitmap (no extra libraries needed)
grid = displayio.Bitmap(W, 32, 2)
palette = displayio.Palette(2)
palette[0] = BLACK
palette.make_transparent(0)
palette[1] = WHITE
for x in range(W):
    grid[x, 9] = 1
    grid[x, 20] = 1
for y in range(9, 32):
    grid[CW, y] = 1
    grid[2 * CW, y] = 1
group.append(displayio.TileGrid(grid, pixel_shader=palette, x=X0, y=0))

title = label.Label(font, text="CodePad", color=WHITE)
title.anchor_point = (0, 0.5)
title.anchored_position = (X0 + 1, TITLE_Y)
group.append(title)

status = label.Label(font, text="Ready", color=WHITE)
status.anchor_point = (1, 0.5)
status.anchored_position = (X0 + W - 1, TITLE_Y)
group.append(status)

SHORTCUTS = {
    0: ("Copy",  (MOD, Keycode.C)),
    1: ("Paste", (MOD, Keycode.V)),
    2: ("Cut",   (MOD, Keycode.X)),
    3: ("Undo",  (MOD, Keycode.Z)),
    4: ("Redo",  (MOD, Keycode.SHIFT, Keycode.Z)),
    5: ("Save",  (MOD, Keycode.S)),
}
ENCODER_BUTTON = 6

cells = []
for i in range(6):
    col, row = i % 3, i // 3
    cell = label.Label(font, text=SHORTCUTS[i][0], color=WHITE)
    cell.anchor_point = (0.5, 0.5)
    cell.anchored_position = (X0 + col * CW + CW // 2, ROW_Y[row])
    group.append(cell)
    cells.append(cell)

display.root_group = group

STATUS_TIMEOUT = 2.0
active_set_at = 0
active_cell = None

def clear_active():
    global active_cell
    status.text = "Ready"
    if active_cell is not None:
        active_cell.color = WHITE
        active_cell.background_color = None
        active_cell = None

def show(text, cell=None):
    global active_set_at, active_cell
    clear_active()
    status.text = text[:10]
    if cell is not None:
        cell.color = BLACK
        cell.background_color = WHITE
        active_cell = cell
    active_set_at = time.monotonic()

keys = keypad.Keys(
    (board.D10, board.D8, board.D6, board.D9, board.D7, board.D3, board.D2),
    value_when_pressed=False,
    pull=True,
    interval=0.02,
)

encoder = rotaryio.IncrementalEncoder(board.D0, board.D1)
last_position = encoder.position

while True:
    position = encoder.position
    delta = position - last_position
    if delta:
        code = (ConsumerControlCode.VOLUME_INCREMENT if delta > 0
                else ConsumerControlCode.VOLUME_DECREMENT)
        for _ in range(abs(delta)):
            cc.send(code)
        last_position = position
        show("Vol " + ("+" if delta > 0 else "-"))

    event = keys.events.get()
    if event and event.pressed:
        n = event.key_number
        if n == ENCODER_BUTTON:
            cc.send(ConsumerControlCode.MUTE)
            show("Mute")
        elif n in SHORTCUTS:
            name, combo = SHORTCUTS[n]
            kbd.send(*combo)
            show(name, cells[n])

    if (status.text != "Ready" or active_cell is not None) and \
            time.monotonic() - active_set_at > STATUS_TIMEOUT:
        clear_active()