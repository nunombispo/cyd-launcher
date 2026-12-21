# Remote app list. Imported only when the menu's Library bar is tapped.
# Does not import a downloaded file. The next launch soft-resets into it.
import gc
import json
import os
import time

MAX_APP = 48 * 1024
MAX_INDEX = 8 * 1024
MAX_REDIRECTS = 3
_HEADER_LIMIT = 2048
_ROW_MAX = 7

_pick = {"i": None, "menu": False}
_panel = None


def parse_url(url):
    """Return scheme, host, port, path. path includes the query."""
    if url.startswith("https://"):
        scheme = "https"
        rest = url[8:]
        port = 443
    elif url.startswith("http://"):
        scheme = "http"
        rest = url[7:]
        port = 80
    else:
        raise ValueError("need http or https")
    if not rest or "@" in rest.split("/")[0]:
        raise ValueError("bad url")
    slash = rest.find("/")
    if slash < 0:
        hostport = rest
        path = "/"
    else:
        hostport = rest[:slash]
        path = rest[slash:]
    if not hostport:
        raise ValueError("bad url")
    if hostport.count(":") > 1:
        raise ValueError("bad url")
    if ":" in hostport:
        host, port_s = hostport.rsplit(":", 1)
        if not port_s.isdigit():
            raise ValueError("bad port")
        port = int(port_s)
    else:
        host = hostport
    if not host or not path.startswith("/"):
        raise ValueError("bad url")
    return scheme, host, port, path


def join_file(index_url, filename):
    """File URL next to the index. filename is one path segment."""
    if not filename or "/" in filename or "\\" in filename or filename.startswith("."):
        raise ValueError("bad file")
    if not filename.endswith(".py"):
        raise ValueError("not a py file")
    base = index_url.split("?", 1)[0]
    slash = base.rfind("/")
    if slash < 0:
        raise ValueError("bad index url")
    return base[:slash + 1] + filename


def parse_index(text):
    """List of {name, file}. Skips entries that are not one .py file."""
    data = json.loads(text)
    apps = data.get("apps") if isinstance(data, dict) else None
    if not isinstance(apps, list):
        raise ValueError("bad index")
    found = []
    seen = {}
    for item in apps:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        filename = item.get("file")
        if not isinstance(name, str) or not name.isidentifier():
            continue
        if not isinstance(filename, str):
            continue
        try:
            join_file("http://h/index.json", filename)
        except ValueError:
            continue
        if name in seen:
            continue
        seen[name] = True
        found.append({"name": name, "file": filename})
    found.sort(key=lambda item: item["name"])
    return found


def install_app(name, data, apps_dir="/apps"):
    """Write data to apps_dir/name.py via a temp file. A failed write leaves the old file."""
    if not name.isidentifier():
        raise ValueError("bad name")
    if not data or len(data) > MAX_APP:
        raise ValueError("too big")
    if data[:1] == b"<":
        raise ValueError("not python")
    try:
        os.listdir(apps_dir + "/" + name)
    except OSError:
        pass
    else:
        raise ValueError("name is a folder")
    path = apps_dir + "/" + name + ".py"
    tmp = path + ".tmp"
    bak = path + ".bak"
    try:
        os.remove(tmp)
    except OSError:
        pass
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        os.remove(bak)
    except OSError:
        pass
    existed = True
    try:
        os.stat(path)
    except OSError:
        existed = False
    if existed:
        os.rename(path, bak)
    try:
        os.rename(tmp, path)
    except OSError:
        if existed:
            try:
                os.rename(bak, path)
            except OSError:
                pass
        raise
    if existed:
        try:
            os.remove(bak)
        except OSError:
            pass


def _sendall(sock, data):
    sent = 0
    while sent < len(data):
        n = sock.send(data[sent:])
        if not n:
            raise OSError("send")
        sent += n


def _recv_headers(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        if len(data) > _HEADER_LIMIT:
            raise OSError("headers")
        chunk = sock.recv(256)
        if not chunk:
            break
        data += chunk
    mark = data.find(b"\r\n\r\n")
    if mark < 0:
        raise OSError("headers")
    return data[:mark], data[mark + 4:]


def _read_body(sock, first, length, limit):
    if length is not None and length > limit:
        raise OSError("too big")
    buf = first
    while True:
        if length is not None and len(buf) >= length:
            return buf[:length]
        if len(buf) > limit:
            raise OSError("too big")
        chunk = sock.recv(512)
        if not chunk:
            break
        buf += chunk
    if length is not None and len(buf) < length:
        raise OSError("short read")
    if len(buf) > limit:
        raise OSError("too big")
    return buf


def _request(scheme, host, port, path, limit):
    import socket

    addrinfo = socket.getaddrinfo(host, port)
    sock = None
    err = None
    for ai in addrinfo:
        try:
            sock = socket.socket(ai[0], ai[1], ai[2])
            sock.settimeout(10)
            sock.connect(ai[-1])
            err = None
            break
        except OSError as exc:
            err = exc
            if sock is not None:
                sock.close()
            sock = None
    if sock is None:
        raise err if err else OSError("dns")
    try:
        if scheme == "https":
            import ssl
            try:
                sock = ssl.wrap_socket(sock, server_hostname=host)
            except TypeError:
                sock = ssl.wrap_socket(sock)
        host_header = host
        if (scheme == "http" and port != 80) or (scheme == "https" and port != 443):
            host_header = host + ":" + str(port)
        req = (
            "GET " + path + " HTTP/1.0\r\n"
            "Host: " + host_header + "\r\n"
            "User-Agent: cyd-launcher\r\n"
            "Connection: close\r\n\r\n"
        )
        _sendall(sock, req.encode())
        head, first = _recv_headers(sock)
        lines = head.split(b"\r\n")
        parts = lines[0].split(b" ")
        if len(parts) < 2:
            raise OSError("bad status")
        status = int(parts[1])
        headers = {}
        for line in lines[1:]:
            if b":" not in line:
                continue
            key, value = line.split(b":", 1)
            headers[key.strip().lower()] = value.strip()
        if b"chunked" in headers.get(b"transfer-encoding", b""):
            raise OSError("chunked")
        length = None
        if b"content-length" in headers:
            length = int(headers[b"content-length"])
        body = _read_body(sock, first, length, limit)
        location = headers.get(b"location")
        if location is not None:
            location = location.decode()
        return status, location, body
    finally:
        sock.close()


def fetch(url, limit=MAX_APP):
    """GET url. Follows a few redirects. Raises OSError or ValueError."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        scheme, host, port, path = parse_url(current)
        status, location, body = _request(scheme, host, port, path, limit)
        if status in (301, 302, 303, 307, 308):
            if not location:
                raise OSError("redirect")
            if location.startswith("http://") or location.startswith("https://"):
                current = location
            elif location.startswith("/"):
                current = scheme + "://" + host
                if (scheme == "http" and port != 80) or (scheme == "https" and port != 443):
                    current += ":" + str(port)
                current += location
            else:
                raise OSError("redirect")
            continue
        if status != 200:
            raise OSError("http " + str(status))
        return body
    raise OSError("redirect")


def _installed(name):
    try:
        os.stat("/apps/" + name + ".py")
    except OSError:
        return False
    return True


def _on_touch(x, y):
    if y >= 212:
        _pick["menu"] = True
        return
    row = (y - 28) // 24
    if 0 <= row < _ROW_MAX and (32 + row * 24) <= 188:
        _pick["i"] = row


def _setup():
    import cyd

    global _panel
    gc.collect()
    display, backlight, touch = cyd.display_setup(
        320, 240, rotation=90, touch_handler=_on_touch
    )
    cyd.set_backlight_brightness(backlight, 80)
    # Two-USB CYD only.
    # display.invert(True)
    _panel = (display, backlight, touch)
    return display


def _release_panel():
    global _panel
    if not _panel:
        return
    display, backlight, touch = _panel
    _panel = None
    try:
        touch.int_pin.irq(handler=None)
    except Exception:
        pass
    try:
        backlight.duty(0)
        backlight.deinit()
    except Exception:
        pass
    try:
        touch.spi.deinit()
    except Exception:
        pass
    try:
        display.cleanup()
    except Exception:
        pass
    gc.collect()


def _fetch_offscreen(url, limit):
    """Drop the panel first. TLS and a 48 KB body do not fit beside the SPI objects."""
    _release_panel()
    try:
        return fetch(url, limit)
    finally:
        _setup()


def _draw_bar(display, title):
    from ili9341 import color565

    black = color565(0, 0, 0)
    yellow = color565(255, 204, 0)
    display.fill_rectangle(0, 0, 320, 24, yellow)
    display.draw_text8x8(8, 8, title[:36], black, background=yellow)
    display.fill_rectangle(0, 212, 320, 28, yellow)
    display.draw_text8x8(8, 220, "Menu", black, background=yellow)


def _draw_list(display, apps, title):
    from ili9341 import color565

    black = color565(0, 0, 0)
    white = color565(255, 255, 255)
    display.clear(black)
    _draw_bar(display, title)
    if not apps:
        display.draw_text8x8(8, 40, "No apps in index", white)
        return
    for i, item in enumerate(apps[:_ROW_MAX]):
        y = 32 + i * 24
        display.draw_text8x8(8, y + 8, item["name"][:16], white)
        if _installed(item["name"]):
            display.draw_text8x8(248, y + 8, "ok", white)


def _draw_message(display, title, text):
    from ili9341 import color565

    white = color565(255, 255, 255)
    black = color565(0, 0, 0)
    display.clear(black)
    _draw_bar(display, title)
    y = 40
    rest = text
    while rest and y < 200:
        display.draw_text8x8(8, y, rest[:36], white)
        rest = rest[36:]
        y += 16


def _library_url():
    try:
        import secrets
    except ImportError:
        return ""
    return getattr(secrets, "LIBRARY_URL", "") or ""


def _connect():
    import cyd
    import secrets

    return cyd.connect_wifi(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)


def show(display, backlight, touch):
    """Library screen. Menu bar soft-resets back to the local list."""
    import launcher

    global _panel
    _panel = (display, backlight, touch)
    touch.int_handler = _on_touch
    _pick["i"] = None
    _pick["menu"] = False

    url = _library_url()
    if not url:
        _draw_message(display, "Library", "Set LIBRARY_URL in secrets.py")
        while not _pick["menu"]:
            time.sleep_ms(50)
        launcher.home()

    _draw_message(display, "Library", "Connecting")
    try:
        ok = _connect()
    except Exception as exc:
        print("library", exc)
        ok = False
    if not ok:
        _draw_message(_panel[0], "Library", "No Wi-Fi")
        while not _pick["menu"]:
            time.sleep_ms(50)
        launcher.home()

    _draw_message(_panel[0], "Library", "Fetching")
    try:
        raw = _fetch_offscreen(url, MAX_INDEX)
        apps = parse_index(raw.decode())
    except Exception as exc:
        print("library", exc)
        _draw_message(_panel[0], "Library", str(exc)[:72])
        while not _pick["menu"]:
            time.sleep_ms(50)
        launcher.home()

    display = _panel[0]
    _draw_list(display, apps, "Library")
    while not _pick["menu"]:
        time.sleep_ms(50)
        row = _pick["i"]
        if row is None:
            continue
        _pick["i"] = None
        if row >= len(apps) or row >= _ROW_MAX:
            continue
        item = apps[row]
        _draw_message(_panel[0], "Library", "Installing " + item["name"])
        try:
            file_url = join_file(url, item["file"])
            body = _fetch_offscreen(file_url, MAX_APP)
            install_app(item["name"], body)
        except Exception as exc:
            print("library", item["name"], exc)
            _draw_list(_panel[0], apps, str(exc)[:16] or "failed")
            continue
        _draw_list(_panel[0], apps, "Library")
    launcher.home()
