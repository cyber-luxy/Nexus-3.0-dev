import os
import psycopg

url = os.environ.get("NEXUS_TEST_DATABASE_URL")

if not url:
    raise SystemExit(
        "ERRO: conexao de testes nao configurada!"
    )

print("NEXUS 3.0 - TABELA DE RECUPERACAO")

confirmacao = input(
    "Confirmou no Neon que a conexao pertence a branch nexus-antispam-test? Digite SIM: "
)

if confirmacao.strip().upper() != "SIM":
    raise SystemExit("Operacao cancelada.")

sql = """
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id UUID NOT NULL
        REFERENCES nexus_users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_password_reset_user
ON password_reset_tokens(user_id);
"""

with psycopg.connect(url, connect_timeout=15) as conn:
    conn.execute(sql)

print("SUCESSO! TABELA DE RECUPERACAO CRIADA!")
print("Nenhuma senha foi alterada.")
