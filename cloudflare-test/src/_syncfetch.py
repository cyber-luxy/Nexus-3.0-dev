"""fetch sincrono para Pyodide/Workers (JSPI via run_sync), com tempo por host."""
import time
from urllib.parse import urlsplit

import js
from pyodide.ffi import run_sync, to_js

STATS = {}  # host -> [chamadas, ms]


class FetchError(Exception):
    pass


def sync_fetch(method, url, headers=None, body=None, timeout=30):
    host = urlsplit(url).hostname or "?"
    t0 = time.perf_counter()
    try:
        return _fetch(method, url, headers, body, timeout)
    finally:
        s = STATS.setdefault(host, [0, 0])
        s[0] += 1
        s[1] += int((time.perf_counter() - t0) * 1000)


def _fetch(method, url, headers, body, timeout):
    init = {"method": method.upper(), "headers": dict(headers or {})}
    if body is not None:
        init["body"] = body if isinstance(body, str) else to_js(bytes(body))
    if timeout:
        init["signal"] = js.AbortSignal.timeout(int(timeout * 1000))
    try:
        resp = run_sync(js.fetch(url, to_js(init, dict_converter=js.Object.fromEntries)))
        buf = run_sync(resp.arrayBuffer())
    except Exception as exc:
        raise FetchError(str(exc)) from exc
    hdrs = {}
    for pair in js.Array.from_(resp.headers.entries()):
        hdrs[str(pair[0]).lower()] = str(pair[1])
    return int(resp.status), hdrs, buf.to_bytes()