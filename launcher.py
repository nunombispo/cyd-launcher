# RTC record and app discovery for the CYD menu. Only this module writes
# the record.
#
# Offset 0: magic b"CYD2". Anything else means no app.
# Offset 4: fail count for the current app.
# Offset 5: app token, UTF-8, null-terminated, 64 bytes max.
# Example tokens: b"tally" from /apps, b"sd:tally" from the card at /sd.
import machine
import micropython

MAGIC = b"CYD2"
PATH_MAX = 64
FAIL_LIMIT = 2

APPS_DIR = "/apps"
SD_MOUNT = "/sd"
SD_APPS_DIR = "/sd/apps"
_SD_PREFIX = "sd:"

_boot_pin = None


def _rtc():
    return machine.RTC()


def clear():
    _rtc().memory(b"")


def read():
    raw = _rtc().memory()
    if len(raw) < 6 or raw[:4] != MAGIC:
        return None, 0
    fails = raw[4]
    end = raw.find(b"\x00", 5)
    if end < 0:
        end = min(len(raw), 5 + PATH_MAX)
    try:
        token = raw[5:end].decode()
    except UnicodeError:
        return None, 0
    if not token:
        return None, fails
    return token, fails


def write(token, fails=0):
    body = token.encode()[:PATH_MAX]
    _rtc().memory(MAGIC + bytes([fails & 0xFF]) + body + b"\x00")


def parse(token):
    """Split a record token into (from_card, app_name)."""
    if token.startswith(_SD_PREFIX):
        return True, token[len(_SD_PREFIX):]
    return False, token


def home():
    clear()
    machine.soft_reset()


def launch(token):
    _from_card, name = parse(token)
    if not name.isidentifier():
        raise ValueError("bad app name")
    write(token, 0)
    machine.soft_reset()


def begin(token, fails):
    """Call immediately before import. False means this app has crashed enough."""
    if fails >= FAIL_LIMIT:
        return False
    write(token, fails + 1)
    return True


def owns_radio(token):
    """True when <apps>/<name>.wifi contains 'own'. Data file, not an import.

    The launcher never connects, so this only marks an app whose access point
    the give-up path has to tear down through home().
    """
    if not token:
        return False
    from_card, name = parse(token)
    if not name.isidentifier():
        return False
    base = SD_APPS_DIR if from_card else APPS_DIR
    try:
        with open(base + "/" + name + ".wifi") as fh:
            mode = fh.read()
    except OSError:
        return False
    return mode.strip().lower() == "own"


def prepare(token):
    """Point imports at the app's root. Call after any SD mount, before import."""
    import os
    import sys

    _from_card, name = parse(token)
    root = SD_APPS_DIR if _from_card else APPS_DIR
    os.chdir(root)
    for path in ("/", root):
        if path not in sys.path:
            sys.path.insert(0, path)
    return name


def _scan_root(root, found, seen, prefix=""):
    import os

    try:
        entries = os.listdir(root)
    except OSError:
        return
    for entry in entries:
        if entry.startswith(".") or entry == "__pycache__":
            continue
        if entry.endswith(".py"):
            if entry == "__init__.py":
                continue
            name = entry[:-3]
        else:
            try:
                if "__init__.py" not in os.listdir(root + "/" + entry):
                    continue
            except OSError:
                continue
            name = entry
        if name.startswith("__") or not name.isidentifier():
            continue
        if name in seen:
            continue
        seen.add(name)
        found.append(prefix + name)


def discover(sd=False):
    """App tokens the menu can launch. Flash first, then the card. Flash wins."""
    found = []
    seen = set()
    _scan_root(APPS_DIR, found, seen)
    if sd:
        _scan_root(SD_APPS_DIR, found, seen, _SD_PREFIX)
    found.sort(key=lambda token: token.split(":")[-1])
    return found


def _go_home(_):
    home()


def arm_home_button():
    """Tap BOOT (GPIO 0) to return to the menu. Keep the Pin referenced."""
    global _boot_pin
    pin = machine.Pin(0, machine.Pin.IN, machine.Pin.PULL_UP)

    def _on_boot(_pin):
        micropython.schedule(_go_home, 0)

    pin.irq(trigger=machine.Pin.IRQ_FALLING, handler=_on_boot)
    _boot_pin = pin
