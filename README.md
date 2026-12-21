# CYD Launcher

MicroPython app menu for the Cheap Yellow Display (ESP32-2432S028). One app at a time. Choosing an app stores its module name in RTC memory and soft-resets. The menu is not in memory while the app runs.

Plain `.py` only. No `.mpy`, no frozen modules, no custom firmware.

## Hardware

Classic CYD: ESP32-WROOM, 4 MB flash, no PSRAM, ILI9341 320×240, XPT2046 touch. Landscape, `rotation=90`.

The two-USB board inverts colours. Uncomment `display.invert(True)` after `display_setup` in `main.py` and in each app.

## What this is not

Not a firmware switcher. Not LVGL. Not an SD-card browser. The display already holds `SPI(1)` and the touch holds `SPI(2)`, so the SD socket is out of scope until one of those hosts is free.

## Layout

Files at the repo root are the files that go on the board:

```
boot.py           Wi-Fi, then return. Does not touch the display.
main.py           Menu, or import the chosen app.
launcher.py       RTC record, home, launch.
cyd.py            Display and touch helper.
ili9341.py
xpt2046.py
xglcd_font.py     Imported by cyd.py. The 12x24 font file is not required.
apps/             One app per module.
secrets.py        On the device only. Copy from secrets.example.py.
```

An app is `apps/<name>.py` or `apps/<name>/__init__.py`. The stored name is `apps.tally`, not a path. Names that are not identifiers are skipped.

## Flash

Stock ESP32 MicroPython. From this directory, after editing a device-local `secrets.py`:

```
cp secrets.example.py secrets.py
mpremote cp boot.py main.py launcher.py cyd.py ili9341.py xpt2046.py xglcd_font.py secrets.py :
mpremote mkdir :apps
mpremote cp apps/__init__.py apps/tally.py :apps/
mpremote reset
```

`mpremote cp` of a directory is fine too if your mpremote version supports it. Do not commit `secrets.py`.

Wi-Fi reconnects on every app switch. `cyd.connect_wifi` cycles the STA interface because a soft reboot can leave "Wifi Internal State Error". Apps must not connect themselves. Empty or missing `secrets.py` is fine: the menu still runs, Wi-Fi just fails.

## Using it

The menu lists up to eight names. Tap a row. The board resets into that app.

Back to the menu:

- Tap the yellow Home bar at the bottom of the app (`y >= 212`).
- Or tap BOOT. Do not hold it. GPIO 0 held across reset is download mode.

A Python exception is written to `/crash.log` (overwritten) and the next boot is the menu. A crash that resets the board before that handler runs is counted. The same app is abandoned after two of those.

## Writing an app

Top-level code runs on import. Do not use `if __name__ == "__main__"`, or the launcher imports the file and nothing happens.

The app calls `cyd.display_setup(320, 240, rotation=90, touch_handler=...)` itself, after its imports and `gc.collect()`. The touch handler only sets a flag. Call `launcher.home()` from the loop, never from the handler. Do not open `SPI(1)` or `SPI(2)`. Do not call `connect_wifi`.

`mpremote run apps/tally.py` skips `main.py`. The example still inits the display, so that works. Home then soft-resets into the menu if `main.py` is installed.

`draw_text8x8` allocates `len(text) * 128` bytes. Keep labels short. The menu draws at most 16 characters.

## Recovery

A `boot.py` that loops delays USB serial. Ctrl-C on the REPL, then `os.remove("main.py")` if the dispatcher is the problem. Reflashing the firmware alone keeps the filesystem, so a stuck `boot.py` survives it. Erase the filesystem if the REPL never appears.

## Credits

Display drivers are from [rdagger/micropython-ili9341](https://github.com/rdagger/micropython-ili9341) (MIT). `cyd.py` is the board helper in this repo. See `THIRD_PARTY.md`.
