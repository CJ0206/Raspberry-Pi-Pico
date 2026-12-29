# A very small web server: the settings page, the zone list, and a JSON API.
import asyncio
import json

MAX_BODY = 4096
PAGES = {
    "/": ("web/index.html", "text/html; charset=utf-8", "no-cache"),
    "/zones.txt": ("web/zones.txt", "text/plain; charset=utf-8", "no-cache"),
}


async def _reply(w, status, ctype, body, cache="no-store"):
    w.write("HTTP/1.0 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\nCache-Control: {}\r\n"
            "Connection: close\r\n\r\n".format(status, ctype, len(body), cache).encode())
    w.write(body)
    await w.drain()


async def _send_file(w, path, ctype, cache):
    w.write("HTTP/1.0 200 OK\r\nContent-Type: {}\r\nCache-Control: {}\r\n"
            "Connection: close\r\n\r\n".format(ctype, cache).encode())
    buf = bytearray(1024)
    with open(path, "rb") as f:
        while True:
            n = f.readinto(buf)
            if not n:
                break
            w.write(bytes(memoryview(buf)[:n]))
            await w.drain()


async def _read_request(r):
    first = (await r.readline()).decode().split()
    if len(first) < 2:
        return None
    length = 0
    ctype = ""
    for _ in range(60):
        line = await r.readline()
        if line in (b"\r\n", b"\n", b""):
            break
        k, _, v = line.decode().partition(":")
        k = k.lower()
        if k == "content-length":
            length = int(v)
        elif k == "content-type":
            ctype = v.strip().lower()
    if not 0 <= length <= MAX_BODY:
        raise ValueError("Request too large")
    body = await r.readexactly(length) if length else b""
    return first[0], first[1].split("?")[0], ctype, body


def _json(data):
    return json.dumps(data).encode()


def handler(app):
    # app needs: status() and async apply(dict); apply raises ValueError
    async def handle(r, w):
        try:
            req = await asyncio.wait_for(_read_request(r), 5)
            if req is None:
                return
            method, path, ctype, body = req
            if method == "GET" and path in PAGES:
                await _send_file(w, *PAGES[path])
            elif method == "GET" and path == "/api/status":
                await _reply(w, "200 OK", "application/json", _json(app.status()))
            elif method == "GET" and path == "/api/settings":
                await _reply(w, "200 OK", "application/json", _json(app.settings))
            elif method == "POST" and path == "/api/settings":
                # Insisting on JSON stops other websites posting to the clock
                if not ctype.startswith("application/json"):
                    raise ValueError("Send JSON")
                await app.apply(json.loads(body))
                await _reply(w, "200 OK", "application/json", _json(app.settings))
            else:
                await _reply(w, "404 Not Found", "text/plain", b"Not found")
        except ValueError as e:
            try:
                await _reply(w, "400 Bad Request", "application/json", _json({"error": str(e)}))
            except OSError:
                pass
        except (OSError, EOFError, asyncio.TimeoutError):
            pass  # the browser went away
        except Exception as e:
            print("Web error:", repr(e))
        finally:
            try:
                w.close()
                await w.wait_closed()
            except OSError:
                pass
    return handle


async def start(app, port=80):
    return await asyncio.start_server(handler(app), "0.0.0.0", port)
