"""Substituto minimo do requests (get/post/put/delete/Session) sobre fetch."""
import json as _json
from types import SimpleNamespace
from urllib.parse import urlencode

from _syncfetch import sync_fetch, FetchError


class RequestException(IOError): pass
class HTTPError(RequestException): pass
class ConnectionError(RequestException): pass
class Timeout(RequestException): pass

exceptions = SimpleNamespace(RequestException=RequestException, HTTPError=HTTPError,
                             ConnectionError=ConnectionError, Timeout=Timeout)


class Response:
    def __init__(self, status, headers, content, url):
        self.status_code, self.headers, self.content, self.url = status, headers, content, url
        self.encoding = "utf-8"

    @property
    def ok(self):
        return self.status_code < 400

    @property
    def text(self):
        return self.content.decode(self.encoding or "utf-8", "replace")

    def json(self, **kw):
        return _json.loads(self.text, **kw)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPError("%s Error for url: %s" % (self.status_code, self.url))


def request(method, url, params=None, headers=None, json=None, data=None, timeout=30, **_):
    headers = dict(headers or {})
    if params:
        url += ("&" if "?" in url else "?") + urlencode(params, doseq=True)
    body = None
    if json is not None:
        body = _json.dumps(json)
        headers.setdefault("Content-Type", "application/json")
    elif isinstance(data, dict):
        body = urlencode(data, doseq=True)
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif data is not None:
        body = data
    if isinstance(timeout, (tuple, list)):
        timeout = max(timeout)
    try:
        status, hdrs, content = sync_fetch(method, url, headers, body, timeout)
    except FetchError as exc:
        raise ConnectionError(str(exc)) from exc
    return Response(status, hdrs, content, url)


def get(url, **kw): return request("GET", url, **kw)
def post(url, **kw): return request("POST", url, **kw)
def put(url, **kw): return request("PUT", url, **kw)
def delete(url, **kw): return request("DELETE", url, **kw)


class Session:
    def __init__(self):
        self.headers = {}

    def request(self, method, url, **kw):
        kw["headers"] = {**self.headers, **(kw.get("headers") or {})}
        return request(method, url, **kw)

    def get(self, url, **kw): return self.request("GET", url, **kw)
    def post(self, url, **kw): return self.request("POST", url, **kw)
    def close(self): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False