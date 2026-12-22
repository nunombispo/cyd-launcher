# CYD Launcher

A menu for MicroPython apps on the Cheap Yellow Display (ESP32-2432S028). It lists the modules under `/apps`, writes the one you tap into RTC memory, and soft-resets. `main.py` then imports that module and nothing else. The menu is not in RAM while the app runs.

Stock `ESP32_GENERIC` firmware. Every file here is plain `.py`. No `.mpy`, no frozen module, no board-specific build.

## Why

I wanted several MicroPython programs on one CYD, and a way to pick one from the touchscreen. I did not want a custom firmware, and I did not want compiled libraries. The board has to run the same `.py` files I can edit from the REPL.

The classic CYD is an ESP32-WROOM with 4 MB of flash, 520 KB of SRAM, and no PSRAM. A 320×240 RGB565 frame is 153600 bytes. A menu that stays loaded while an app also draws is fighting for a heap that is already short. That rules out the projects that assume a bigger machine. MicroPythonOS does not list this board, and it wants its own firmware. The LVGL MicroPython builds published for this panel assume PSRAM.

[bmorcelli/Launcher](https://github.com/bmorcelli/Launcher) does run on the CYD, and it is the wrong tool for this job. It boots whole `.bin` images from a custom 4 MB partition table, which is what you want for dual-boot firmware. It does not switch a Python file, and it reformats the FAT filesystem those images use.

[MicroHydra](https://github.com/echo-lalia/MicroHydra) is the closest existing design: one app, the path kept across a reset, `main.py` imports it or draws the menu. It targets the Cardputer and the T-Deck, it is GPL-3.0, and it pushes `.mpy` because raw `.py` costs more RAM when the launcher and the app are both resident. I kept the reset and left that tree alone. Once the menu is gone, compiling the app from source is the same cost the app would pay anyway.

`exec()` does not get you there either. It runs the compiler at runtime, and an import made that way stays in `sys.modules` when the call returns. `machine.soft_reset()` throws the interpreter away, which is the isolation, and it does not need a compiled library.

## How a switch works

`boot.py` runs on power-up and on every soft reset. It calls `esp32.bt_controller_mem_release()`, which returns about 40 KB on the original ESP32 if you are not using Bluetooth, then returns. It connects only when an app is about to start and that app did not claim the radio. The menu does not use the network, and launching an app soft-resets anyway, so a connect before the list would be wasted. It must not call `display_setup`. Globals from `boot.py` are still set when `main.py` starts, and a `Display` left there holds `SPI(1)`. The next `display_setup` would open that host again.

`main.py` reads `RTC.memory()`. On the ESP32 that buffer is 2048 bytes and it survives a soft reset. It does not survive a power cycle, so a cold boot shows the menu. The record is four bytes of magic (`CYD1`), one fail-count byte, and a null-terminated module name, 64 bytes at most. The name is a module (`apps.tally`), not a path. The menu finds it with `os.listdir`. It does not import an app to read its title.

A valid record increments the fail count and imports the module. If the import raises, the traceback overwrites `/crash.log`, the record is cleared, and the board soft-resets into the menu. If the board resets before that handler runs, the fail count is still there. Two of those and the name is dropped.

A tap on the menu writes the name with a fail count of 0 and calls `machine.soft_reset()`. `machine.reset()` would drop the IP stack as well. Soft reset clears Python objects and most peripherals, and keeps the network at the IP layer. That includes an access point a previous app started. `boot.py` turns both interfaces off before it decides. For a normal app it then calls `cyd.connect_wifi`, which cycles STA again because this chip can come back with "Wifi Internal State Error", and waits up to 10 seconds. Those apps do not connect themselves.

## Advantages

The app is the only Python program loaded. It can take the framebuffer without the menu still sitting in the heap. You change a `.py` file and reset. No `mpy-cross`, no partition change, no second firmware.

Wi-Fi for a normal app is connected on the boot that launches it, not while the menu is on screen. A missing `secrets.py` does not block the menu. An app that wants its own access point opts out of that connect. See below.

You can leave an app without a serial cable. The contract is a Home bar at `y >= 212`. A short press on BOOT (GPIO 0) does the same thing: `launcher.home()` clears the record and soft-resets. The `Pin` is stored on the `launcher` module. A local that nobody references gets collected, and the IRQ goes with it.

A crashing app does not stay selected. A Python exception returns you to the menu. Two resets that skip the exception handler abandon that module instead of boot-looping it.

## Disadvantages

A switch is a full boot, but the menu boot only turns the radio off. The 10 second STA cycle happens when you launch an app that uses `secrets.py`, not when you open the list. An app that owns the radio skips that wait. Home tears an AP down and does not join anything. There is no in-process return that keeps your variables. The RTC record is the only app state that crosses a launch.

The menu is a text list. Seven names, 16 characters drawn, and a Library bar at `y >= 212`. `draw_text8x8` allocates `len(text) * 128` bytes for the glyph buffer, so a long label is a heap problem, not a style problem. No icons, no paging. The Library bar is the remote list, below.

The microSD socket is unused. `cyd.display_setup` already owns both hardware SPI hosts. `SPI(1)` is the panel: SCK 14, MOSI 13, CS 15, DC 2, RST 16, backlight PWM on 21. `SPI(2)` is the touch: SCK 25, MOSI 32, MISO 39, CS 33, INT 36. On this chip `machine.SDCard` slot 2 is an SPI host (default pins SCK 18, CS 5, MISO 19, MOSI 23, which is the CYD socket) and that host cannot be shared. Mount the card while both objects are alive and the mount fails, or the panel or the touch loses its bus. Apps stay on the internal flash until the touch moves off `SPI(2)`.

The touch callback runs from the pin IRQ. `xpt2046.py` calls your handler and then sleeps. Set a flag. Do not draw, allocate, or call `launcher.home()` from that handler. Do it from the loop.

BOOT is the download-mode strap. Tap it. Hold it across the reset that `home()` triggers and the chip comes up in the ROM downloader instead of the menu.

`boot.py` has to return, or USB serial is late. A soft reset from the raw REPL, which is what `mpremote` uses, skips `main.py`. Each app calls `display_setup` itself so `mpremote run apps/tally.py` still works.

Nothing in this tree has been run on a board yet. The files compile, and the pin map is the one in `cyd.py`. I have not confirmed a tap surviving a soft reset on the panel.

## Hardware

ESP32-2432S028. ESP32-WROOM, 4 MB flash, no PSRAM, 2.8 inch ILI9341, resistive XPT2046. Landscape: `cyd.display_setup(320, 240, rotation=90)`.

The two-USB board inverts colours. Uncomment `display.invert(True)` after every `display_setup`, in `main.py` and in each app. That board's USB-C socket has no CC resistors, so a C-to-C cable often never enumerates. Use a USB-A to USB-C cable if the port is dead.

## Files

What you copy to the board is the repo root.

```
boot.py           Wi-Fi only when an app is launching. Does not open the display.
main.py           Menu, or import the chosen module.
launcher.py       RTC record, home, launch, BOOT irq.
library.py        Remote list. Connects only after the Library bar is tapped.
cyd.py            Display, touch, Wi-Fi helper.
ili9341.py
xpt2046.py
xglcd_font.py     Imported by cyd.py. The 12x24 font file is not required.
apps/             One module per app.
secrets.py        Device only. Copy from secrets.example.py.
```

An app is `apps/<name>.py` or `apps/<name>/__init__.py`. Names that are not identifiers are skipped. `/apps/__init__.py` has to exist or `import apps.tally` fails.

## Flash

From this directory, after you have edited a device-local `secrets.py`:

```
cp secrets.example.py secrets.py
mpremote cp boot.py main.py launcher.py library.py cyd.py ili9341.py xpt2046.py xglcd_font.py secrets.py :
mpremote mkdir :apps
mpremote cp apps/__init__.py apps/tally.py :apps/
mpremote reset
```

Do not commit `secrets.py`.

## Writing an app

Top-level code runs on import. An `if __name__ == "__main__"` guard means the launcher imports the file and nothing happens.

Import what you need, call `gc.collect()`, then `cyd.display_setup(320, 240, rotation=90, touch_handler=...)`. The handler sets a flag. The loop calls `launcher.home()` when `y` was at least 212, or when you otherwise want the menu. Do not open `SPI(1)` or `SPI(2)`. Do not call `connect_wifi`.

`apps/tally.py` is the smallest module that does this. It counts taps and draws a Home bar. No network, no font file.

## An app that starts its own AP

`boot.py` joins the network in `secrets.py` before the app runs, unless the app claims the radio. Soft reset does not turn an AP off, so leaving that to the app would also leave the AP broadcasting after Home.

For `apps/portal.py` (or `apps/portal/__init__.py`), add `/apps/portal.wifi` containing only:

```
own
```

`boot.py` reads that file, turns STA and AP off, and does not connect. The app then starts the AP. Password stays in the app, or in a file you do not commit. Eight characters minimum, or pass no password for an open network.

```python
import cyd

ap = cyd.start_ap("cyd-setup", "change-me")
print(ap.ifconfig())
```

`start_ap` drops STA first, so the AP can pick a channel. Home, or a crash that returns to the menu, runs `boot.py` again with an empty RTC record. That turns the AP off and shows the list. It does not join `secrets.py`. The next app that wants the upstream network connects on its own launch.

If you want both, do not write the `.wifi` file. Let `boot.py` join upstream, then call `cyd.start_ap("cyd-setup", "change-me", drop_sta=False)`. The AP has to use the STA channel. Home still tears the AP down.

## Remote list

The apps you can download do not live in this repo. They live in a separate repo, `cyd-apps`, plus `index.json`. This tree is the menu. That tree is the catalog. They change for different reasons, and a downloaded file should not be a commit here. It is not published yet.

The board does not know that URL until you set `LIBRARY_URL` in `secrets.py`. Empty means the Library bar tells you to set it and does not connect. There is no built-in catalog.

Tap Library. The menu connects, turns the panel off, and GETs the index. The panel comes back with up to seven names. A name that is already in `/apps` is marked `ok`. Tap one and it fetches every path in that entry into `/apps/.incoming`, then swaps the old app out. A one-file app lands as `/apps/<name>.py`. A folder app lands as `/apps/<name>/` with `__init__.py` inside. If a fetch fails, the previous app stays. The new files are not imported in this process. Menu soft-resets, and you launch it from the local list the same way as `tally`.

An entry is either `name.py` or a folder of files under `name/`, plus an optional `name.wifi`. Eight files, 48 KB each, 128 KB for the app. The index is capped at 8 KB. `draw_text8x8` still truncates the name to 16 characters.

HTTP on a machine the board can reach is the path that works. From the catalog repo, `python3 -m http.server 8000`, then `LIBRARY_URL = "http://<that-lan-ip>:8000/index.json"`. Do not point it at `127.0.0.1` on a different computer. HTTPS is implemented, and the panel is released before the socket opens, because a TLS handshake on this chip is short of contiguous heap. I have not confirmed GitHub raw from a board. If that fails, serve the same files over HTTP on the LAN. The catalog apps assume this launcher is already on the board. They import `cyd` and `launcher`. They are not a second copy of the drivers.

## If the board wedges

Ctrl-C on the REPL, then `os.remove("main.py")` if the dispatcher is the problem. Reflashing the firmware alone keeps the filesystem, so a stuck `boot.py` survives it. Erase the filesystem if the REPL never appears.

`/crash.log` is the last Python exception the dispatcher caught. A reset that skipped that handler leaves the previous log in place and bumps the fail count instead.

## Credits

`ili9341.py`, `xpt2046.py`, and `xglcd_font.py` are from [rdagger/micropython-ili9341](https://github.com/rdagger/micropython-ili9341), MIT. `cyd.py` is the board helper in this repo. See `THIRD_PARTY.md`.
