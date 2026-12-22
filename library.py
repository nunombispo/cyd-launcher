# Remote app list. Imported only when the menu's Library bar is tapped.
# Does not import a downloaded file. The next launch soft-resets into it.
import gc
import json
import os
import time

MAX_APP = 48 * 1024
MAX_APP_TOTAL = 128 * 1024
MAX_FILES = 8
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


def _safe_rel(filename):
    """Relative catalog path. No URL, no .., no hidden segment."""
    if not filename or filename.startswith("/") or "\\" in filename or ":" in filename:
        raise ValueError("bad file")
    parts = filename.split("/")
    if len(parts) > 4:
        raise ValueError("bad file")
    for part in parts:
        if not part or part in (".", "..") or part.startswith("."):
            raise ValueError("bad file")
        if part.endswith(".mpy"):
            raise ValueError("no mpy")
    return parts


def join_file(index_url, filename):
    """Path relative to the index directory. Not a URL."""
    _safe_rel(filename)
    base = index_url.split("?", 1)[0]
    slash = base.rfind("/")
    if slash < 0:
        raise ValueError("bad index url")
    return base[: slash + 1] + filename


def app_files(item):
    """files list, or the older single file key. None if the entry is unusable."""
    files = item.get("files")
    if files is None and isinstance(item.get("file"), str):
        files = [item["file"]]
    if not isinstance(files, list) or not files or len(files) > MAX_FILES:
        return None
    cleaned = []
    for filename in files:
        if not isinstance(filename, str):
            return None
        try:
            _safe_rel(filename)
        except ValueError:
            return None
        cleaned.append(filename)
    if len(set(cleaned)) != len(cleaned):
        return None
    return cleaned


def app_kind(name, files):
    """module is name.py. package is name/__init__.py plus other files under name/. name.wifi is optional."""
    wifi = name + ".wifi"
    rest = [filename for filename in files if filename != wifi]
    if not rest:
        raise ValueError("no app file")
    if rest == [name + ".py"]:
        return "module"
    init = name + "/__init__.py"
    if init not in rest:
        raise ValueError("no __init__.py")
    prefix = name + "/"
    for filename in rest:
        if not filename.startswith(prefix):
            raise ValueError("bad file")
    return "package"


def _is_dir(path):
    try:
        os.listdir(path)
    except OSError:
        return False
    return True


def _exists(path):
    try:
        os.stat(path)
    except OSError:
        return False
    return True


def _rmtree(path):
    try:
        names = os.listdir(path)
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    for entry in names:
        _rmtree(path + "/" + entry)
    try:
        os.rmdir(path)
    except OSError:
        pass


def _mkdirs(path):
    cur = ""
    for part in path.split("/"):
        if not part:
            cur = "/"
            continue
        cur = (cur + part) if cur == "/" else (cur + "/" + part)
        if cur == "/":
            continue
        try:
            os.mkdir(cur)
        except OSError:
            pass


def stage_root(apps_dir="/apps"):
    return apps_dir + "/.incoming"


def abort_stage(apps_dir="/apps"):
    _rmtree(stage_root(apps_dir))


def stage_file(filename, data, apps_dir="/apps"):
    """Write one downloaded file under .incoming. The menu skips that name."""
    _safe_rel(filename)
    if not data or len(data) > MAX_APP:
        raise ValueError("too big")
    if filename.endswith(".py") and data[:1] == b"<":
        raise ValueError("not python")
    path = stage_root(apps_dir) + "/" + filename
    _mkdirs(path[: path.rfind("/")])
    tmp = path + ".tmp"
    try:
        os.remove(tmp)
    except OSError:
        pass
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.rename(tmp, path)


def _move_aside(path, bak):
    if not _exists(path):
        return False
    _rmtree(bak)
    os.rename(path, bak)
    return True


def _restore(path, bak, moved):
    if not moved:
        return
    if _exists(path):
        _rmtree(path)
    try:
        os.rename(bak, path)
    except OSError:
        pass


def commit_app(name, files, apps_dir="/apps"):
    """Swap the staged app into place. A failed swap puts the previous app back."""
    if not name.isidentifier():
        raise ValueError("bad name")
    kind = app_kind(name, files)
    incoming = stage_root(apps_dir)
    py_path = apps_dir + "/" + name + ".py"
    dir_path = apps_dir + "/" + name
    wifi_path = apps_dir + "/" + name + ".wifi"
    py_bak = py_path + ".bak"
    dir_bak = dir_path + ".bak"
    wifi_bak = wifi_path + ".bak"
    moved_py = moved_dir = moved_wifi = False
    placed_py = placed_dir = placed_wifi = False
    try:
        moved_py = _move_aside(py_path, py_bak)
        moved_dir = _move_aside(dir_path, dir_bak)
        moved_wifi = _move_aside(wifi_path, wifi_bak)
        if kind == "module":
            os.rename(incoming + "/" + name + ".py", py_path)
            placed_py = True
        else:
            os.rename(incoming + "/" + name, dir_path)
            placed_dir = True
        if (name + ".wifi") in files:
            os.rename(incoming + "/" + name + ".wifi", wifi_path)
            placed_wifi = True
    except OSError:
        if placed_py:
            try:
                os.remove(py_path)
            except OSError:
                pass
        if placed_dir:
            _rmtree(dir_path)
        if placed_wifi:
            try:
                os.remove(wifi_path)
            except OSError:
                pass
        _restore(py_path, py_bak, moved_py)
        _restore(dir_path, dir_bak, moved_dir)
        _restore(wifi_path, wifi_bak, moved_wifi)
        raise
    for bak in (py_bak, dir_bak, wifi_bak):
        _rmtree(bak)
    abort_stage(apps_dir)


def install_remote(index_url, name, files):
    """Fetch every file with the panel off, then swap. One failure leaves the old app."""
    app_kind(name, files)
    abort_stage()
    _release_panel()
    try:
        total = 0
        for filename in files:
            body = fetch(join_file(index_url, filename), MAX_APP)
            total += len(body)
            if total > MAX_APP_TOTAL:
                raise ValueError("too big")
            stage_file(filename, body)
            del body
            gc.collect()
        commit_app(name, files)
    finally:
        abort_stage()
        _setup()


def parse_index(text):
    """List of {name, files}. Skips an entry whose paths are not one app."""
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
        if not isinstance(name, str) or not name.isidentifier():
            continue
        files = app_files(item)
        if not files:
            continue
        try:
            app_kind(name, files)
        except ValueError:
            continue
        if name in seen:
            continue
        seen[name] = True
        found.append({"name": name, "files": files})
    found.sort(key=lambda item: item["name"])
    return found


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
    if _exists("/apps/" + name + ".py"):
        return True
    return _exists("/apps/" + name + "/__init__.py")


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
            install_remote(url, item["name"], item["files"])
        except Exception as exc:
            print("library", item["name"], exc)
            _draw_list(_panel[0], apps, str(exc)[:16] or "failed")
            continue
        _draw_list(_panel[0], apps, "Library")
    launcher.home()
