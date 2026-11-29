"""Ponte Worker -> app Flask (WSGI)."""
import os
import pathlib

import compat_workers  # noqa: F401  (threading/urllib/pbkdf2 antes de importar o app)

# Pre-carrega o que e pesado no nivel do modulo: o Python Workers tira um snapshot
# de memoria no deploy, entao isso sai do caminho da primeira requisicao.
try:
    import flask  # noqa: F401
    import jinja2  # noqa: F401
    import werkzeug.routing  # noqa: F401
    import werkzeug.security  # noqa: F401
    import werkzeug.middleware.proxy_fix  # noqa: F401
    import workers.wsgi  # noqa: F401
    import PIL.Image  # noqa: F401
except Exception as _exc:  # nunca derruba o Worker
    print("[nexus] preload parcial:", repr(_exc))

_app = None
_store = None

# variaveis lidas pelo codigo (lista fixa: nada de varrer o bundle a cada cold start)
_ENV = [
    "AI_HORDE_API_KEY", "AI_HORDE_BASE_URL", "AI_HORDE_MODEL", "AI_HORDE_TIMEOUT",
    "DATABASE_URL", "EMAILJS_PRIVATE_KEY", "EMAILJS_PUBLIC_KEY", "EMAILJS_SERVICE_ID",
    "EMAILJS_TEMPLATE_ID", "GROQ_API_KEY", "NEXUS_DEBUG", "NEXUS_ENV",
    "NEXUS_INIT_DB", "NEXUS_PROXY_HOPS", "NEXUS_PUBLIC_URL", "NEXUS_RATE_LIMIT",
    "SECRET_KEY",
]


def _load_env(env):
    carregadas = []
    for nome in _ENV:
        try:
            valor = getattr(env, nome)
        except Exception:
            continue
        if isinstance(valor, str) and valor.strip():
            os.environ[nome] = valor.strip()
            carregadas.append(nome)
    print("[nexus] variaveis carregadas:", ", ".join(carregadas) or "(nenhuma)")


def _tolerate_readonly_mkdir():
    orig = pathlib.Path.mkdir

    def safe(self, *a, **k):
        try:
            return orig(self, *a, **k)
        except OSError:
            return None

    pathlib.Path.mkdir = safe


def get_app(env):
    global _app, _store
    if _app is None:
        _load_env(env)
        _tolerate_readonly_mkdir()

        # media_store em R2, antes de o app importar o modulo original
        import core.storage.media_store as ms
        from r2_media import R2MediaStore
        _store = R2MediaStore(getattr(env, "MEDIA", None), ms.ALLOWED_TYPES,
                              ms.validate_media, ms.MAX_MEDIA_SIZE)
        ms.media_store = _store

        # o schema ja existe no Neon: pula o init_db do import (NEXUS_INIT_DB=1 forca)
        import database
        if os.environ.get("NEXUS_INIT_DB") != "1":
            database.init_db = lambda *a, **k: None

        from app import app as flask_app

        import jinja2
        from _templates_bundle import TEMPLATES
        flask_app.jinja_env.loader = jinja2.DictLoader(TEMPLATES)

        _app = flask_app
    return _app


async def _handle_inner(request, env):
    from workers import wsgi
    app = get_app(env)
    if _store is not None:
        _store.bucket = getattr(env, "MEDIA", None)
    return await wsgi.fetch(app, request, env)

_visto = False


async def handle(request, env):
    global _visto
    import time
    import _syncfetch
    frio = not _visto
    _visto = True
    _syncfetch.STATS.clear()
    t0 = time.perf_counter()
    resp = await _handle_inner(request, env)
    total = int((time.perf_counter() - t0) * 1000)
    rede = "; ".join("%s:%dx/%dms" % (h[:18], c, ms) for h, (c, ms) in _syncfetch.STATS.items()) or "-"
    try:
        caminho = str(request.url).split("/", 3)[-1][:60]
        print("[nexus] /%s total=%dms%s rede: %s" % (caminho, total, " (cold)" if frio else "", rede))
        resp.headers.set("Server-Timing", 'app;dur=%d, net;desc="%s"' % (total, rede.replace('"', "'")))
    except Exception:
        pass
    return resp