"""
NEXUS - senhas compativeis com Werkzeug (Render) e com o Worker (Pyodide).
No Pyodide nao existem hashlib.scrypt nem hashlib.pbkdf2_hmac, e o WebCrypto
aceita no maximo 100000 iteracoes. Formato: pbkdf2:sha256:100000$salt$hex
"""
import hmac
import json
import secrets
import string

DEFAULT_ITERATIONS = 100_000
MAX_ITERATIONS = 100_000
_ALPHABET = string.ascii_letters + string.digits
_ALGOS = {"sha256": "SHA-256", "sha512": "SHA-512", "sha1": "SHA-1"}


def parse(stored):
    try:
        method, salt, expected = str(stored).split("$", 2)
        scheme, algo, iterations = method.split(":")
        if scheme != "pbkdf2" or algo not in _ALGOS:
            return None
        return algo, int(iterations), salt, expected
    except (ValueError, TypeError):
        return None


def hash_kind(stored):
    stored = str(stored or "")
    if stored.startswith("pbkdf2:"):
        return "pbkdf2"
    if stored.startswith("scrypt:"):
        return "scrypt"
    return "other"


def needs_upgrade(stored):
    parsed = parse(stored)
    return parsed is None or parsed[1] > MAX_ITERATIONS or parsed[0] != "sha256"


async def derive_hex(password, salt, iterations, algo="sha256"):
    from js import Object, TextEncoder, Uint8Array, crypto
    from pyodide.ffi import to_js

    if iterations > MAX_ITERATIONS:
        raise ValueError("WebCrypto da Cloudflare aceita ate %d iteracoes." % MAX_ITERATIONS)

    enc = TextEncoder.new()
    key = await crypto.subtle.importKey(
        "raw", enc.encode(password), "PBKDF2", False, to_js(["deriveBits"])
    )
    params = to_js(
        {
            "name": "PBKDF2",
            "salt": enc.encode(salt),
            "iterations": iterations,
            "hash": _ALGOS[algo],
        },
        dict_converter=Object.fromEntries,
    )
    bits_len = {"sha1": 160, "sha256": 256, "sha512": 512}[algo]
    bits = await crypto.subtle.deriveBits(params, key, bits_len)
    return bytes(Uint8Array.new(bits).to_py()).hex()


async def hash_password(password, iterations=DEFAULT_ITERATIONS):
    salt = "".join(secrets.choice(_ALPHABET) for _ in range(16))
    digest = await derive_hex(password, salt, iterations)
    return "pbkdf2:sha256:%d$%s$%s" % (iterations, salt, digest)


async def verify_password(stored, password):
    parsed = parse(stored)
    if not parsed:
        return False
    algo, iterations, salt, expected = parsed
    if iterations > MAX_ITERATIONS:
        return False
    computed = await derive_hex(password, salt, iterations, algo)
    return hmac.compare_digest(computed, expected)


async def verify_legacy_via_origin(env, email, password):
    """Hashes scrypt (ou PBKDF2 > 100000): confirma a senha no Flask do Render.
    Precisa da variavel LEGACY_ORIGIN, ex.: https://nexus-ai.onrender.com"""
    from js import Object, fetch
    from pyodide.ffi import to_js

    origin = str(getattr(env, "LEGACY_ORIGIN", "") or "").rstrip("/")
    if not origin.startswith("https://"):
        return False

    resp = await fetch(
        origin + "/api/auth/login",
        to_js(
            {
                "method": "POST",
                "headers": {"Content-Type": "application/json", "Origin": origin},
                "body": json.dumps({"email": email, "password": password}),
            },
            dict_converter=Object.fromEntries,
        ),
    )
    return resp.status == 200