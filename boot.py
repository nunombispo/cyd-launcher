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
    import cyd
    import launcher

    # Soft reset keeps the radio. Drop a previous app's AP either way.
    # The menu does not use the network, and a launch soft-resets again,
    # so connecting here would only delay the list.
    cyd.release_radio()
    module_name, _fails = launcher.read()
    if module_name and not launcher.owns_radio(module_name):
        import secrets
        cyd.connect_wifi(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
    elif module_name:
        print("wifi: app owns the radio")
except Exception as exc:
    print("wifi", exc)
