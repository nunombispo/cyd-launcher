# Dispatcher. Shows the menu, or imports the app named in RTC memory.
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


def _run(token):
    from_card, _name = launcher.parse(token)
    if from_card:
        import cyd
        if not cyd.mount_sd():
            raise RuntimeError("no sd card")
    __import__(launcher.prepare(token))


def main():
    token, fails = launcher.read()
    if token:
        if not launcher.begin(token, fails):
            _log(RuntimeError("gave up on " + token))
            owned = launcher.owns_radio(token)
            launcher.clear()
            if owned:
                launcher.home()
        else:
            try:
                _run(token)
            except Exception as exc:
                _log(exc)
                launcher.clear()
            launcher.home()
    menu()


def menu():
    import gc
    import cyd

    gc.collect()
    cyd.mount_sd()
    display, backlight, _touch = cyd.display_setup(
        320, 240, rotation=90, touch_handler=_on_menu_touch
    )
    cyd.set_backlight_brightness(backlight, 80)
    # Two-USB CYD only. Colours are inverted on that panel.
    # display.invert(True)

    tokens = launcher.discover(sd=True)
    global _pending
    _pending = {"i": None, "names": tokens}
    _draw(display, tokens)

    while _pending["i"] is None:
        time.sleep_ms(50)
    launcher.launch(tokens[_pending["i"]])


def _on_menu_touch(x, y):
    # Pin IRQ. Set a flag only. Do not draw, allocate, or reset here.
    if not _pending:
        return
    names = _pending["names"]
    if not names:
        return
    row = (y - 28) // 24
    if 0 <= row < len(names) and (32 + row * 24) <= 200:
        _pending["i"] = row


def _draw(display, tokens):
    from ili9341 import color565

    black = color565(0, 0, 0)
    white = color565(255, 255, 255)
    yellow = color565(255, 204, 0)
    display.clear(black)
    display.fill_rectangle(0, 0, 320, 24, yellow)
    display.draw_text8x8(8, 8, "Apps", black, background=yellow)
    if not tokens:
        display.draw_text8x8(8, 40, "No apps", white)
        return
    for i, token in enumerate(tokens):
        y = 32 + i * 24
        if y > 200:
            break
        display.draw_text8x8(8, y + 8, token[:_LABEL_MAX], white)


main()
