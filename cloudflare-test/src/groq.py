"""Substituto minimo do SDK groq (so chat.completions.create, sem stream)."""
import json
import os
from types import SimpleNamespace

from _syncfetch import sync_fetch, FetchError


class APIError(Exception):
    def __init__(self, message, status_code=None, body=None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class APIStatusError(APIError): pass
class RateLimitError(APIStatusError): pass
class AuthenticationError(APIStatusError): pass
class APIConnectionError(APIError): pass
class APITimeoutError(APIConnectionError): pass


def _ns(o):
    if isinstance(o, dict):
        return SimpleNamespace(**{k: _ns(v) for k, v in o.items()})
    if isinstance(o, list):
        return [_ns(x) for x in o]
    return o


class _Completions:
    def __init__(self, client):
        self._c = client

    def create(self, **kw):
        if kw.get("stream"):
            raise NotImplementedError("stream=True ainda nao suportado no shim")
        timeout = kw.pop("timeout", None) or self._c.timeout
        body = json.dumps({k: v for k, v in kw.items() if v is not None})
        try:
            status, _h, raw = sync_fetch(
                "POST", self._c.base_url + "/chat/completions",
                {"Authorization": "Bearer " + self._c.api_key, "Content-Type": "application/json"},
                body, timeout)
        except FetchError as exc:
            raise APIConnectionError(str(exc)) from exc
        text = raw.decode("utf-8", "replace")
        if status >= 400:
            cls = {429: RateLimitError, 401: AuthenticationError}.get(status, APIStatusError)
            raise cls("Groq HTTP %s: %s" % (status, text[:300]), status_code=status, body=text)
        return _ns(json.loads(text))


class _Chat:
    def __init__(self, client):
        self.completions = _Completions(client)


class Groq:
    def __init__(self, api_key=None, base_url="https://api.groq.com/openai/v1", timeout=60, **_):
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.chat = _Chat(self)