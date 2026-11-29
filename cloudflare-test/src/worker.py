"""
NEXUS - Worker de teste da migracao (runtime nativo, sem Flask).
Rotas: /  /hash  /hash-vector  /hash-compat  /stream  /db  /ratelimit
Obs.: dentro do Worker os relogios quase nao avancam durante CPU; meca pelo
"tempo" do curl.
"""
import asyncio
import json
import time
from urllib.parse import parse_qs, urlparse

import asyncpg
from js import Object, TextEncoder, TransformStream
from js import Response as JSResponse
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint

import passwords
import ratelimit

TEST_PASSWORD = "SenhaDeTeste123!"
# Calculado fora do Worker: pbkdf2 sha256, salt "saltdeteste12345", 100000
EXPECTED = "00d8db73fbb04b3d781ac9acb8ea62f5face7ca962345e8ccd14ab6134acc795"


def _int(qs, name, default, low, high):
    try:
        value = int(qs.get(name, [default])[0])
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _float(qs, name, default, low, high):
    try:
        value = float(qs.get(name, [default])[0])
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


async def connect(env):
    hd = env.HYPERDRIVE
    return await asyncpg.connect(
        host=hd.host, port=int(hd.port), user=hd.user,
        password=hd.password, database=hd.database, ssl=False,
    )


try:
    import flask_entry  # noqa: F401  (preload do Flask no snapshot)
except Exception as _exc:
    print("preload falhou:", repr(_exc))


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        url = urlparse(request.url)
        path = url.path.rstrip("/") or "/"
        qs = parse_qs(url.query)

        try:
            if path == "/_rotas":
                return Response.json({"rotas": [
                    "/hash?n=100000", "/hash-vector", "/hash-compat",
                    "/stream?n=5&delay=1", "/db",
                    "/ratelimit?key=teste&limit=3&window=60",
                ]})

            if path == "/hash":
                return Response.json(await self.route_hash(qs))

            if path == "/hash-vector":
                got = await passwords.derive_hex(TEST_PASSWORD, "saltdeteste12345", 100_000)
                return Response.json({"igual_ao_esperado": got == EXPECTED, "obtido": got})

            if path == "/hash-compat":
                return Response.json({
                    "hash": await passwords.hash_password(TEST_PASSWORD),
                    "senha": TEST_PASSWORD,
                })

            if path == "/stream":
                return self.route_stream(qs)

            if path == "/db":
                conn = await connect(self.env)
                try:
                    return Response.json({"select_1": await conn.fetchval("SELECT 1")})
                finally:
                    await conn.close()

            if path == "/ratelimit":
                return Response.json(await self.route_ratelimit(qs))

            if path == "/_diag":
                import hashlib
                return Response.json({"scrypt": hasattr(hashlib, "scrypt"), "pbkdf2": hasattr(hashlib, "pbkdf2_hmac")})
            from flask_entry import handle
            return await handle(request, self.env)

        except Exception as exc:
            import traceback
            detalhe = traceback.format_exc() if url.hostname in ("127.0.0.1", "localhost") else None
            return Response.json({"erro": repr(exc), "traceback": detalhe}, status=500)

    async def route_hash(self, qs):
        n = _int(qs, "n", 100_000, 1_000, 2_000_000)
        stored = await passwords.hash_password(TEST_PASSWORD, n)
        return {
            "iteracoes": n,
            "formato": stored.split("$")[0],
            "verifica_certa": await passwords.verify_password(stored, TEST_PASSWORD),
            "verifica_errada": await passwords.verify_password(stored, "senha-errada"),
        }

    def route_stream(self, qs):
        n = _int(qs, "n", 5, 1, 50)
        delay = _float(qs, "delay", 1.0, 0.0, 5.0)

        encoder = TextEncoder.new()
        stream = TransformStream.new()
        writer = stream.writable.getWriter()

        def line(obj):
            return encoder.encode(json.dumps(obj) + "\n")

        async def pump():
            try:
                await writer.write(line({"type": "start"}))
                for i in range(1, n + 1):
                    await asyncio.sleep(delay)
                    await writer.write(line({"type": "delta", "text": "parte %d " % i}))
                await writer.write(line({"type": "done"}))
            except Exception:
                pass
            finally:
                try:
                    await writer.close()
                except Exception:
                    pass

        asyncio.ensure_future(pump())

        init = to_js(
            {"headers": {
                "Content-Type": "application/x-ndjson; charset=utf-8",
                "Cache-Control": "no-cache, no-transform",
            }},
            dict_converter=Object.fromEntries,
        )
        return JSResponse.new(stream.readable, init)

    async def route_ratelimit(self, qs):
        key = str(qs.get("key", ["teste"])[0])[:100]
        limit = _int(qs, "limit", 3, 1, 100)
        window = _int(qs, "window", 60, 1, 86_400)

        conn = await connect(self.env)
        try:
            await ratelimit.ensure_schema(conn)
            allowed = await ratelimit.hit(conn, "teste:" + key, limit, window)
        finally:
            await conn.close()

        return {"chave": key, "limite": limit, "janela_s": window, "permitido": allowed}
