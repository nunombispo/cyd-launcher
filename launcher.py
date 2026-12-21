# RTC record for the CYD menu. Only this module writes it.
#
# Offset 0: magic b"CYD1". Anything else means no app.
# Offset 4: fail count for the current module.
# Offset 5: module name, UTF-8, null-terminated, 64 bytes max.
# Example name: b"apps.tally" — a module, not a filesystem path.
import machine
import micropython

MAGIC = b"CYD1"
PATH_MAX = 64
FAIL_LIMIT = 2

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
        path = raw[5:end].decode()
    except UnicodeError:
        return None, 0
    if not path:
        return None, fails
    return path, fails


def write(path, fails=0):
    body = path.encode()[:PATH_MAX]
    _rtc().memory(MAGIC + bytes([fails & 0xFF]) + body + b"\x00")


def home():
    clear()
    machine.soft_reset()


def launch(module_name):
    write(module_name, 0)
    machine.soft_reset()


def begin(module_name, fails):
    """Call immediately before import. False means this path has crashed enough."""
    if fails >= FAIL_LIMIT:
        return False
    write(module_name, fails + 1)
    return True


def owns_radio(module_name):
    """True when /apps/<name>.wifi contains 'own'. Data file, not an import."""
    if not module_name or not module_name.startswith("apps."):
        return False
    top = module_name[5:].split(".")[0]
    if not top.isidentifier():
        return False
    try:
        with open("/apps/" + top + ".wifi") as fh:
            mode = fh.read()
    except OSError:
        return False
    return mode.strip().lower() == "own"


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
