"""Ponte Worker -> app Flask (WSGI). O app so e importado na primeira requisicao."""
import os
import pathlib
import re

import compat_workers  # noqa: F401  (threading/urllib antes de importar o app)

_app = None
_store = None

_FIXOS = ["NEXUS_ENV", "SECRET_KEY", "DATABASE_URL", "GROQ_API_KEY", "NEXUS_PROXY_HOPS",
          "RESEND_API_KEY"]
_PADRAO = re.compile(r"""(?:getenv|environ\.get|environ)\s*[\(\[]\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]""")


def _nomes_de_env():
    """Nomes de variaveis usados no codigo empacotado (os.getenv / os.environ)."""
    nomes = set(_FIXOS)
    raiz = os.path.dirname(os.path.abspath(__file__))
    for pasta, _dirs, arquivos in os.walk(raiz):
        for nome in arquivos:
            if nome.endswith(".py") and not nome.startswith("_templates"):
                try:
                    with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                        nomes.update(_PADRAO.findall(f.read()))
                except OSError:
                    pass
    return nomes


def _load_env(env):
    """Copia bindings string (vars/secrets) do Worker para os.environ."""
    carregadas = []
    for nome in sorted(_nomes_de_env()):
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

        from app import app as flask_app

        # templates embutidos (o Worker nao le .html soltos)
        import jinja2
        from _templates_bundle import TEMPLATES
        flask_app.jinja_env.loader = jinja2.DictLoader(TEMPLATES)

        _app = flask_app
    return _app


async def handle(request, env):
    from workers import wsgi
    app = get_app(env)
    if _store is not None:
        _store.bucket = getattr(env, "MEDIA", None)
    return await wsgi.fetch(app, request, env)