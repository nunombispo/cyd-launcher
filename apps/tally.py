# Example app. No network, no font file.
# Top-level code runs on import. Do not wrap this in if __name__ == "__main__".
import gc
import time
import cyd
import launcher
from ili9341 import color565

launcher.arm_home_button()
gc.collect()

BLACK = color565(0, 0, 0)
WHITE = color565(255, 255, 255)
YELLOW = color565(255, 204, 0)

count = 0
dirty = True
home_requested = False


def _on_touch(x, y):
    global count, dirty, home_requested
    if y >= 212:
        home_requested = True
        return
    count += 1
    if count > 999:
        count = 0
    dirty = True


display, backlight, _touch = cyd.display_setup(
    320, 240, rotation=90, touch_handler=_on_touch
)
cyd.set_backlight_brightness(backlight, 80)
# Two-USB CYD only.
# display.invert(True)


def _draw():
    display.clear(BLACK)
    display.draw_text8x8(8, 16, "Tally", YELLOW)
    display.draw_text8x8(8, 48, "Tap to add", WHITE)
    display.draw_text8x8(8, 80, str(count), WHITE)
    display.fill_rectangle(0, 212, 320, 28, YELLOW)
    display.draw_text8x8(8, 220, "Home", BLACK, background=YELLOW)


while True:
    if home_requested:
        launcher.home()
    if dirty:
        _draw()
        dirty = False
    time.sleep_ms(50)
