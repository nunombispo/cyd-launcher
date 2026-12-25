# CYD Launcher

A menu for MicroPython apps on the Cheap Yellow Display (ESP32-2432S028). It lists the apps under `/apps`, and under `/sd/apps` when a microSD card is mounted, writes the one you tap into RTC memory, and soft-resets. `main.py` then imports that app and nothing else. The menu is not in RAM while the app runs. The launcher never touches the network.

Every file here is plain `.py` that runs on stock `ESP32_GENERIC` firmware.

## Why

I wanted several MicroPython programs on one CYD, and a way to pick one from the touchscreen. I did not want a custom firmware or compiled libraries. The board has to run the same `.py` files I can edit from the REPL.

The classic CYD is an ESP32-WROOM with 4 MB of flash, 520 KB of SRAM, and no PSRAM. A 320×240 RGB565 frame is 153600 bytes. A menu that stays loaded while an app also draws is fighting for a heap that is already short. That rules out the projects that assume a bigger machine. MicroPythonOS does not list this board, and it wants its own firmware. The LVGL MicroPython builds published for this panel assume PSRAM.

[bmorcelli/Launcher](https://github.com/bmorcelli/Launcher) does run on the CYD, and it is the wrong tool for this job. It boots whole `.bin` images from a custom 4 MB partition table, which is what you want for dual-boot firmware. It does not switch a Python file, and it reformats the FAT filesystem those images use.

[MicroHydra](https://github.com/echo-lalia/MicroHydra) is the closest existing design: one app, the path kept across a reset, `main.py` imports it or draws the menu. It targets the Cardputer and the T-Deck, it is GPL-3.0, and it pushes `.mpy` because raw `.py` costs more RAM when the launcher and the app are both resident. I kept the reset and left that tree alone. Once the menu is gone, compiling the app from source is the same cost the app would pay anyway.

`exec()` does not get you there either. It runs the compiler at runtime, and an import made that way stays in `sys.modules` when the call returns. `machine.soft_reset()` throws the interpreter away, which is the isolation, and it does not need a compiled library.

## How a switch works

`boot.py` runs on power-up and on every soft reset. It calls `esp32.bt_controller_mem_release()`, which returns about 40 KB on the original ESP32 if you are not using Bluetooth, calls `cyd.release_radio()`, and returns. It does not connect to anything. It must not call `display_setup`. Globals from `boot.py` are still set when `main.py` starts, and a `Display` left there holds `SPI(1)`. The next `display_setup` would open that host again.

`main.py` reads `RTC.memory()`. On the ESP32 that buffer is 2048 bytes and it survives a soft reset. It does not survive a power cycle, so a cold boot shows the menu. The record is four bytes of magic (`CYD2`), one fail-count byte, and a null-terminated token, 64 bytes at most. The token is the app name (`tally`), or `sd:tally` when the app launches from the card. The menu finds apps with `os.listdir`. It does not import an app to read its title.

At launch, `launcher.prepare()` changes the working directory to the app root, `/apps` or `/sd/apps`, puts that root first on `sys.path`, and keeps `/` behind it, so the board helpers resolve from the flash root. Then `main.py` imports the bare name.

A valid record increments the fail count and imports the app. If the import raises, the traceback overwrites `/crash.log`, the record is cleared, and the board soft-resets into the menu. If the board resets before that handler runs, the fail count is still there. Two of those and the name is dropped.

A tap on the menu writes the token with a fail count of 0 and calls `machine.soft_reset()`. `machine.reset()` would drop the radio state as well. Soft reset clears Python objects, filesystem mounts, and most peripherals, and keeps the radio powered. `boot.py` turns both interfaces off before anything else runs.

## Advantages

The app is the only Python program loaded. It can take the framebuffer without the menu still sitting in the heap. You change a `.py` file and reset, and nothing gets compiled first.

The launcher never opens a network connection, and there is no credentials file to create before the menu works. An app that wants Wi-Fi connects itself, after its screen is up.

You can leave an app without a serial cable. A short press on BOOT (GPIO 0) calls `launcher.home()`, which clears the record and soft-resets into the menu. That button is the only way back; an app does not have to draw an exit control. The `Pin` is stored on the `launcher` module. A local that nobody references gets collected, and the IRQ goes with it.

A crashing app does not stay selected. A Python exception returns you to the menu. Two resets that skip the exception handler abandon that module instead of boot-looping it.

## Disadvantages

A switch is a full boot. The menu boot only turns the radio off and stops; there is no network wait anywhere in the launcher. An app that needs Wi-Fi pays the connect itself, with its own credentials, while its screen is already up. There is no in-process return that keeps your variables. The RTC record is the only app state that crosses a launch.

The menu is a text list. Eight names, 16 characters drawn. `draw_text8x8` allocates `len(text) * 128` bytes for the glyph buffer, so every extra character in a label costs heap. The list has no icons and no paging.

The microSD socket runs on a bit-banged SPI because the touch owns the last hardware SPI host. Expect a fraction of hardware SPI speed, and about a second of extra boot while the mount attempt fails on an empty slot. The card path has not been near a board.

The touch callback runs from the pin IRQ. `xpt2046.py` calls your handler and then sleeps. Set a flag. Do not draw, allocate, or call `launcher.home()` from that handler. Do it from the loop.

BOOT is the download-mode strap, and it is the only way back to the menu. Tap it. Hold it across the reset that `home()` triggers and the chip comes up in the ROM downloader instead of the menu.

`boot.py` has to return, or USB serial is late. A soft reset from the raw REPL, which is what `mpremote` uses, skips `main.py`. Each app calls `display_setup` itself so `mpremote run apps/tally.py` still works.

Nothing in this tree has been run on a board yet. The files compile, and the pin map is the one in `cyd.py`. I have not confirmed a tap surviving a soft reset on the panel.

## Hardware

ESP32-2432S028. ESP32-WROOM, 4 MB flash, no PSRAM, 2.8 inch ILI9341, resistive XPT2046. Landscape: `cyd.display_setup(320, 240, rotation=90)`.

The two-USB board inverts colours. Uncomment `display.invert(True)` after every `display_setup`, in `main.py` and in each app. That board's USB-C socket has no CC resistors, so a C-to-C cable often never enumerates. Use a USB-A to USB-C cable if the port is dead.

## Storage

An app is `apps/<name>.py` or `apps/<name>/__init__.py`, plus any extra files it needs under `apps/<name>/`. The name has to be a Python identifier; anything else is skipped, and so are dotfiles. There is no `__init__.py` at the root of `/apps` and the launcher does not need one: the record stores the bare name, and `launcher.prepare()` puts the app root on `sys.path` at launch.

The microSD socket is CS 5, SCK 18, MISO 19, MOSI 23. Those pins belong to the VSPI controller, and the touch driver holds that controller at pins 25/32/39, so `machine.SDCard` cannot run while the touch is up. `cyd.mount_sd()` drives the socket with `machine.SoftSPI` instead, which toggles the pads directly and needs no controller. The card has to be FAT-formatted. Card apps live in `/sd/apps` with the same layout as `/apps`. A name that exists in both places launches from flash.

Soft reset drops a mount, so `main.py` remounts at every boot: once for the menu scan, and again before a card app imports. The pin map is the one CYD projects publish. None of the SD path has run on a board.

## Files

What you copy to the board is the repo root.

```
boot.py           Board bring-up. Returns. Does not open the display.
main.py           Menu, or import the chosen app.
launcher.py       RTC record, app discovery, prepare, home, BOOT irq.
cyd.py            Display, touch, radio helpers, SD mount.
sdcard.py         microSD block driver, from micropython-lib.
ili9341.py
xpt2046.py
xglcd_font.py     Imported by cyd.py. The 12x24 font file is not required.
apps/             One app per file or folder.
```

## Flash

From this directory:

```
mpremote cp boot.py main.py launcher.py cyd.py sdcard.py ili9341.py xpt2046.py xglcd_font.py :
mpremote mkdir :apps
mpremote cp apps/tally.py :apps/
mpremote reset
```

There is no credentials file to create or edit first. Updating from an older copy: the record magic changed from `CYD1` to `CYD2`, so the first boot shows the menu and drops whatever the old record selected.

## Writing an app

Top-level code runs on import. An `if __name__ == "__main__"` guard means the launcher imports the file and nothing happens.

Import what you need, call `gc.collect()`, then `cyd.display_setup(320, 240, rotation=90, touch_handler=...)`. The handler sets a flag. A short press on BOOT returns to the menu, so the app does not have to draw an exit control; if it wants one anyway, its loop can call `launcher.home()`. Do not open `SPI(1)` or `SPI(2)`.

An app that wants Wi-Fi calls `cyd.connect_wifi(ssid, password)` itself, after `display_setup`. That helper cycles the STA interface off and on first, because a soft reset can leave this chip with "Wifi Internal State Error". Keep the credentials in a file you do not commit. The launcher has no network code of its own.

`apps/tally.py` is the smallest module that does this. It counts taps.

## If the board wedges

Ctrl-C on the REPL, then `os.remove("main.py")` if the dispatcher is the problem. Reflashing the firmware alone keeps the filesystem, so a stuck `boot.py` survives it. Erase the filesystem if the REPL never appears.

`/crash.log` is the last Python exception the dispatcher caught. A reset that skipped that handler leaves the previous log in place and bumps the fail count instead.

## Credits

`ili9341.py`, `xpt2046.py`, and `xglcd_font.py` are from [rdagger/micropython-ili9341](https://github.com/rdagger/micropython-ili9341), MIT. `sdcard.py` is from [micropython-lib](https://github.com/micropython/micropython-lib), `micropython/drivers/storage/sdcard`, MIT. `cyd.py` is the board helper in this repo. See `THIRD_PARTY.md`.
