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

# ---- resposta em streaming (nao espera o corpo inteiro) ------------------
import io


class _Headers(dict):
    """Cabecalhos sem diferenca de maiusculas (como http.client.HTTPMessage)."""

    def __init__(self, items=()):
        super().__init__((str(k).lower(), v) for k, v in items)

    def get(self, key, default=None):
        return super().get(str(key).lower(), default)

    def __getitem__(self, key):
        return super().__getitem__(str(key).lower())

    def __contains__(self, key):
        return super().__contains__(str(key).lower())

    def get_content_charset(self, failobj=None):
        for part in (self.get("content-type", "") or "").split(";")[1:]:
            k, _, v = part.strip().partition("=")
            if k.lower() == "charset" and v:
                return v.strip('"')
        return failobj


class _StreamBody(io.RawIOBase):
    """Corpo lido sob demanda do ReadableStream (mesma ideia do workers.wsgi)."""

    def __init__(self, reader):
        self._reader = reader
        self._buf = bytearray()
        self._eof = reader is None

    def readable(self):
        return True

    def readinto(self, b):
        while not self._buf and not self._eof:
            res = run_sync(self._reader.read())
            if res.done:
                self._eof = True
            elif res.value is not None:
                self._buf.extend(res.value.to_bytes())
        if not self._buf:
            return 0
        n = min(len(b), len(self._buf))
        b[:n] = self._buf[:n]
        del self._buf[:n]
        return n

    def close(self):
        if not self.closed and self._reader is not None:
            try:
                if self._eof:
                    self._reader.releaseLock()
                else:
                    run_sync(self._reader.cancel())
            except Exception:
                pass
        super().close()


class StreamResponse(io.BufferedReader):
    def __init__(self, reader, url, status, headers):
        super().__init__(_StreamBody(reader), 8192)
        self.url, self.status, self.code, self.reason = url, status, status, ""
        self.headers = _Headers(headers.items())

    def getcode(self):
        return self.status

    def geturl(self):
        return self.url

    def info(self):
        return self.headers


def sync_fetch_stream(method, url, headers=None, body=None, timeout=30):
    """Volta assim que chegam os cabecalhos: (status, headers, reader_js)."""
    host = urlsplit(url).hostname or "?"
    t0 = time.perf_counter()
    init = {"method": method.upper(), "headers": dict(headers or {})}
    if body is not None:
        init["body"] = body if isinstance(body, str) else to_js(bytes(body))
    if timeout:
        init["signal"] = js.AbortSignal.timeout(int(timeout * 1000))
    try:
        resp = run_sync(js.fetch(url, to_js(init, dict_converter=js.Object.fromEntries)))
    except Exception as exc:
        raise FetchError(str(exc)) from exc
    finally:
        s = STATS.setdefault(host, [0, 0])
        s[0] += 1
        s[1] += int((time.perf_counter() - t0) * 1000)
    hdrs = {}
    for pair in js.Array.from_(resp.headers.entries()):
        hdrs[str(pair[0]).lower()] = str(pair[1])
    reader = resp.body.getReader() if resp.body else None
    return int(resp.status), hdrs, reader
