# Board bring-up. Must return. Do not init the display here: boot.py globals
# survive into main.py, and a leftover Display holds the SPI host.
# The launcher never connects to a network. An app that wants Wi-Fi calls
# cyd.connect_wifi itself, once its screen is up.
import esp32
import gc

try:
    esp32.bt_controller_mem_release()
except Exception:
    pass
gc.collect()

try:
    import cyd
    import launcher

    # Soft reset keeps the radio. Drop a previous app's AP or STA either way.
    cyd.release_radio()
    token, _fails = launcher.read()
    if token:
        print("app:", token)
except Exception as exc:
    print("boot", exc)
