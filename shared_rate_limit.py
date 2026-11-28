
"""
NEXUS 3.0 — Antispam compartilhado no PostgreSQL.
Limite padrão: 10 mensagens a cada 60 segundos.
"""

import uuid

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS chat_rate_limits (
    user_id UUID PRIMARY KEY,
    attempts TIMESTAMPTZ[] NOT NULL
        DEFAULT ARRAY[]::TIMESTAMPTZ[]
);
"""


def validate_user_id(user_id):
    return str(uuid.UUID(str(user_id)))


def create_table(conn):
    conn.execute(CREATE_TABLE_SQL)


def consume_limit(conn, user_id, limit=10, window=60):
    """
    Retorna True quando a mensagem é permitida.
    Retorna False quando o limite é atingido.

    A conexão deve usar uma transação, confirmada
    pelo chamador após executar esta função.
    """
    if limit < 1 or window < 1:
        raise ValueError("Limite e janela devem ser positivos.")

    user_id = validate_user_id(user_id)

    # Serializa requisições simultâneas do mesmo usuário.
    # O bloqueio dura até o fim da transação.
    conn.execute(
        """
        SELECT pg_advisory_xact_lock(
            hashtextextended(%s::text, 0)
        )
        """,
        (user_id,),
    )

    row = conn.execute(
        """
        SELECT COALESCE(
            array_agg(t ORDER BY t),
            ARRAY[]::TIMESTAMPTZ[]
        ) AS attempts
        FROM chat_rate_limits AS limits,
             unnest(limits.attempts) AS t
        WHERE limits.user_id = %s
          AND t > clock_timestamp()
              - (%s * INTERVAL '1 second')
        """,
        (user_id, window),
    ).fetchone()

    recent = row["attempts"] or []

    if len(recent) >= limit:
        return False

    conn.execute(
        """
        INSERT INTO chat_rate_limits (user_id, attempts)
        VALUES (
            %s,
            ARRAY[clock_timestamp()]::TIMESTAMPTZ[]
        )
        ON CONFLICT (user_id)
        DO UPDATE SET attempts = array_append(
            %s::TIMESTAMPTZ[],
            clock_timestamp()
        )
        """,
        (user_id, recent),
    )

    return True
