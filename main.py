# Dispatcher. Shows the menu, or imports the module named in RTC memory.
# A soft reset from the raw REPL (mpremote) skips this file. Apps must
# init the display themselves so they still run standalone.
import sys
import time
import launcher

launcher.arm_home_button()

_pending = None
_LABEL_MAX = 16


def _log(exc):
    try:
        with open("/crash.log", "w") as fh:
            sys.print_exception(exc, fh)
    except Exception:
        sys.print_exception(exc)


def _run(module_name):
    __import__(module_name)


def main():
    module_name, fails = launcher.read()
    if module_name:
        if not launcher.begin(module_name, fails):
            _log(RuntimeError("gave up on " + module_name))
            owned = launcher.owns_radio(module_name)
            launcher.clear()
            if owned:
                launcher.home()
        else:
            try:
                _run(module_name)
            except Exception as exc:
                _log(exc)
                launcher.clear()
            launcher.home()
    menu()


def menu():
    import gc
    import os
    import cyd
    from ili9341 import color565

    gc.collect()
    display, backlight, _touch = cyd.display_setup(
        320, 240, rotation=90, touch_handler=_on_menu_touch
    )
    cyd.set_backlight_brightness(backlight, 80)
    # Two-USB CYD only. Colours are inverted on that panel.
    # display.invert(True)

    names = _scan()
    global _pending
    _pending = {"i": None, "names": names, "lib": False}
    _draw(display, names)

    while _pending["i"] is None and not _pending["lib"]:
        time.sleep_ms(50)
    if _pending["lib"]:
        import library
        library.show(display, backlight, _touch)
        return
    launcher.launch("apps." + names[_pending["i"]])


def _on_menu_touch(x, y):
    # Pin IRQ. Set a flag only. Do not draw, allocate, or reset here.
    if not _pending:
        return
    if y >= 212:
        _pending["lib"] = True
        return
    names = _pending["names"]
    if not names:
        return
    row = (y - 28) // 24
    if 0 <= row < len(names) and (32 + row * 24) <= 188:
        _pending["i"] = row


def _app_name(entry):
    if entry.startswith(".") or not entry.isidentifier():
        return None
    return entry


def _scan():
    import os

    found = []
    try:
        entries = os.listdir("/apps")
    except OSError:
        return found
    for entry in entries:
        if entry.endswith(".py"):
            if entry == "__init__.py":
                continue
            name = _app_name(entry[:-3])
            if name:
                found.append(name)
            continue
        name = _app_name(entry)
        if not name:
            continue
        try:
            os.stat("/apps/" + entry + "/__init__.py")
        except OSError:
            continue
        found.append(name)
    found.sort()
    return found


def _draw(display, names):
    from ili9341 import color565

    black = color565(0, 0, 0)
    white = color565(255, 255, 255)
    yellow = color565(255, 204, 0)
    display.clear(black)
    display.fill_rectangle(0, 0, 320, 24, yellow)
    display.draw_text8x8(8, 8, "Apps", black, background=yellow)
    display.fill_rectangle(0, 212, 320, 28, yellow)
    display.draw_text8x8(8, 220, "Library", black, background=yellow)
    if not names:
        display.draw_text8x8(8, 40, "No apps in /apps", white)
        return
    for i, name in enumerate(names):
        y = 32 + i * 24
        if y > 188:
            break
        display.draw_text8x8(8, y + 8, name[:_LABEL_MAX], white)


main()
