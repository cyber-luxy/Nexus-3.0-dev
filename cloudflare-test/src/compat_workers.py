"""Ajustes de runtime para rodar codigo Flask comum dentro de Python Workers."""
import io
import logging
import threading
import time
import urllib.error
import urllib.request

_log = logging.getLogger("compat")
_MIN_SECONDS = 2.0  # duracao minima de cada "thread" inline (evita revelar se o e-mail existe)


def _sleep(seconds):
    if seconds <= 0:
        return
    try:
        import js
        from pyodide.ffi import run_sync
        run_sync(js.scheduler.wait(int(seconds * 1000)))
    except Exception:
        try:
            import js
            from pyodide.ffi import create_proxy, run_sync
            run_sync(js.Promise.new(create_proxy(lambda res, rej: js.setTimeout(res, int(seconds * 1000)))))
        except Exception:
            pass


class _InlineThread:
    """Pyodide nao tem threads: start() executa o alvo na hora."""

    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, *, daemon=None):
        self._target, self._args, self._kwargs = target, args, kwargs or {}
        self.name, self.daemon = name, daemon

    def start(self):
        t0 = time.monotonic()
        try:
            if self._target:
                self._target(*self._args, **self._kwargs)
        except Exception:
            _log.exception("Erro em thread executada inline")
        _sleep(_MIN_SECONDS - (time.monotonic() - t0))

    def run(self):
        self.start()

    def join(self, timeout=None):
        pass

    def is_alive(self):
        return False


threading.Thread = _InlineThread


# ---- urllib.request.urlopen via fetch ---------------------------------
class _Resp(io.BytesIO):
    def __init__(self, url, status, headers, body):
        super().__init__(body)
        self.url, self.status, self.code, self.reason = url, status, status, ""
        self.headers = headers

    def getcode(self):
        return self.status

    def geturl(self):
        return self.url

    def info(self):
        return self.headers


def _urlopen(url, data=None, timeout=None, *args, **kwargs):
    from _syncfetch import sync_fetch
    if isinstance(url, urllib.request.Request):
        full_url, method, body = url.full_url, url.get_method(), url.data
        headers = dict(url.header_items())
    else:
        full_url, method, body, headers = url, "GET", None, {}
    if data is not None:
        body = data
        if method == "GET":
            method = "POST"
    if not isinstance(timeout, (int, float)):
        timeout = 30
    status, hdrs, content = sync_fetch(method, full_url, headers, body, timeout)
    if status >= 400:
        raise urllib.error.HTTPError(full_url, status, "HTTP %s" % status, hdrs, io.BytesIO(content))
    return _Resp(full_url, status, hdrs, content)


urllib.request.urlopen = _urlopen

# ---- hashlib.pbkdf2_hmac (o Python do Pyodide nao traz OpenSSL) ---------
import hashlib

_WEBCRYPTO_ALGOS = {"sha1": "SHA-1", "sha256": "SHA-256", "sha384": "SHA-384", "sha512": "SHA-512"}
_T36 = bytes((x ^ 0x36) for x in range(256))
_T5C = bytes((x ^ 0x5C) for x in range(256))


def _pbkdf2_webcrypto(hash_name, password, salt, iterations, dklen):
    import js
    from pyodide.ffi import run_sync, to_js

    algo = _WEBCRYPTO_ALGOS[hash_name.lower()]
    subtle = js.crypto.subtle
    key = run_sync(subtle.importKey("raw", to_js(bytes(password)), "PBKDF2", False, to_js(["deriveBits"])))
    params = to_js(
        {"name": "PBKDF2", "hash": algo, "salt": to_js(bytes(salt)), "iterations": int(iterations)},
        dict_converter=js.Object.fromEntries,
    )
    bits = run_sync(subtle.deriveBits(params, key, int(dklen) * 8))
    return bits.to_bytes()


def _pbkdf2_python(hash_name, password, salt, iterations, dklen):
    password, salt = bytes(password), bytes(salt)
    proto = hashlib.new(hash_name)
    block, size = proto.block_size, proto.digest_size
    if len(password) > block:
        password = hashlib.new(hash_name, password).digest()
    password = password.ljust(block, b"\0")
    inner = hashlib.new(hash_name, password.translate(_T36))
    outer = hashlib.new(hash_name, password.translate(_T5C))

    def prf(msg):
        i = inner.copy()
        i.update(msg)
        o = outer.copy()
        o.update(i.digest())
        return o.digest()

    out, idx = b"", 1
    while len(out) < dklen:
        u = prf(salt + idx.to_bytes(4, "big"))
        acc = int.from_bytes(u, "big")
        for _ in range(iterations - 1):
            u = prf(u)
            acc ^= int.from_bytes(u, "big")
        out += acc.to_bytes(size, "big")
        idx += 1
    return out[:dklen]


def _pbkdf2_hmac(hash_name, password, salt, iterations, dklen=None):
    if iterations < 1:
        raise ValueError("iterations deve ser >= 1")
    size = hashlib.new(hash_name).digest_size
    dklen = dklen or size
    if hash_name.lower() in _WEBCRYPTO_ALGOS and len(password) > 0:
        try:
            return _pbkdf2_webcrypto(hash_name, password, salt, iterations, dklen)
        except Exception:
            _log.warning("WebCrypto indisponivel; usando PBKDF2 em Python puro")
    return _pbkdf2_python(hash_name, password, salt, iterations, dklen)


if not hasattr(hashlib, "pbkdf2_hmac"):
    hashlib.pbkdf2_hmac = _pbkdf2_hmac


# ---- werkzeug: sem scrypt no Pyodide ------------------------------------
import werkzeug.security as _ws

_orig_gen = _ws.generate_password_hash
_orig_check = _ws.check_password_hash


def _gen(password, method="scrypt", *a, **k):
    if str(method).startswith("scrypt") and not hasattr(hashlib, "scrypt"):
        method = "pbkdf2:sha256:100000"
    return _orig_gen(password, method, *a, **k)


def _check(pwhash, password):
    if isinstance(pwhash, str) and pwhash.startswith("scrypt:") and not hasattr(hashlib, "scrypt"):
        print("[nexus] hash scrypt sem suporte no Worker: conta precisa migrar")
        return False
    return _orig_check(pwhash, password)


_ws.generate_password_hash = _gen
_ws.check_password_hash = _check


# ---- urlopen em streaming -------------------------------------------------
def _urlopen_stream(url, data=None, timeout=None, *args, **kwargs):
    from _syncfetch import StreamResponse, sync_fetch_stream
    if isinstance(url, urllib.request.Request):
        full_url, method, body = url.full_url, url.get_method(), url.data
        headers = dict(url.header_items())
    else:
        full_url, method, body, headers = url, "GET", None, {}
    if data is not None:
        body = data
        if method == "GET":
            method = "POST"
    if not isinstance(timeout, (int, float)):
        timeout = 30
    status, hdrs, reader = sync_fetch_stream(method, full_url, headers, body, timeout)
    resp = StreamResponse(reader, full_url, status, hdrs)
    if status >= 400:
        content = resp.read()
        raise urllib.error.HTTPError(full_url, status, "HTTP %s" % status, hdrs, io.BytesIO(content))
    return resp


urllib.request.urlopen = _urlopen_stream
