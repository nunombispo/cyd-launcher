# Wi-Fi only. Must return. Do not init the display here: boot.py globals
# survive into main.py, and a leftover Display holds the SPI host.
import esp32
import gc

try:
    esp32.bt_controller_mem_release()
except Exception:
    pass
gc.collect()

try:
    import secrets
    import cyd
    cyd.connect_wifi(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
except Exception as exc:
    print("wifi", exc)
