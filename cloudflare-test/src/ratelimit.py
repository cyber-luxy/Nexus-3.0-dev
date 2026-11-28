"""
NEXUS - limites de requisição guardados no Neon.

Os contadores em memória do app.py (_security_buckets, _rate_buckets) não
funcionam em Workers: cada isolate tem a sua cópia e ela some a qualquer momento.
Aqui o estado fica no banco, então vale para todos os isolates.

Uso (conn = conexão asyncpg):
    await ensure_schema(conn)
    if not await hit(conn, f"login-fail:{email}", limit=8, window=900):
        ...  # 429
"""

_SCHEMA_READY = False


async def ensure_schema(conn):
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rate_hits (
            key TEXT NOT NULL,
            at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_rate_hits_key_at ON rate_hits(key, at)"
    )
    _SCHEMA_READY = True


async def hit(conn, key, limit, window):
    """Registra uma tentativa. True = permitida, False = limite atingido."""
    key = str(key)[:300]
    async with conn.transaction():
        # Serializa chamadas simultâneas da mesma chave.
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", key)
        await conn.execute(
            "DELETE FROM rate_hits WHERE key = $1 "
            "AND at < NOW() - make_interval(secs => $2)",
            key,
            float(window),
        )
        used = await conn.fetchval(
            "SELECT COUNT(*) FROM rate_hits WHERE key = $1", key
        )
        if used >= limit:
            return False
        await conn.execute("INSERT INTO rate_hits(key) VALUES ($1)", key)
        return True


async def blocked(conn, key, limit, window):
    """Só consulta (não registra). True quando já passou do limite."""
    used = await conn.fetchval(
        "SELECT COUNT(*) FROM rate_hits WHERE key = $1 "
        "AND at >= NOW() - make_interval(secs => $2)",
        str(key)[:300],
        float(window),
    )
    return used >= limit


async def clear(conn, key):
    """Zera a chave (ex.: depois de um login correto)."""
    await conn.execute("DELETE FROM rate_hits WHERE key = $1", str(key)[:300])


async def purge(conn, older_than_seconds=86400):
    """Limpeza geral; chame de vez em quando."""
    await conn.execute(
        "DELETE FROM rate_hits WHERE at < NOW() - make_interval(secs => $1)",
        float(older_than_seconds),
    )
