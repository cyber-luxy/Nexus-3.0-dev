
import os
import uuid
import psycopg

from password_reset import hash_reset_token, token_expiration


# =========================================================
# NEXUS 3.0 - CONEXAO SEGURA COM O BANCO
# =========================================================

def connect_reset_db():
    url = os.environ.get("DATABASE_URL", "").strip()
    environment = os.environ.get(
        "NEXUS_ENV", "development"
    ).strip().lower()

    if not url:
        raise RuntimeError("DATABASE_URL nao configurada.")

    if environment == "production":
        if not os.environ.get("SECRET_KEY"):
            raise RuntimeError(
                "SECRET_KEY obrigatoria em producao."
            )

    elif environment == "development":
        test_url = os.environ.get(
            "NEXUS_TEST_DATABASE_URL", ""
        ).strip()

        if not test_url or url != test_url:
            raise RuntimeError(
                "Protecao: desenvolvimento exige "
                "DATABASE_URL igual a NEXUS_TEST_DATABASE_URL."
            )

    else:
        raise RuntimeError("NEXUS_ENV invalido.")

    return psycopg.connect(url)


# =========================================================
# CRIAR LINK DE RECUPERACAO
# =========================================================

def create_password_reset(user_id, token):
    user_id = uuid.UUID(str(user_id))
    token_hash = hash_reset_token(token)
    expires_at = token_expiration()

    with connect_reset_db() as conn:
        with conn.cursor() as cur:

            # Confirma que a conta existe e esta ativa.
            cur.execute("""
                SELECT id
                FROM nexus_users
                WHERE id = %s
                  AND is_active = TRUE
                FOR UPDATE
            """, (user_id,))

            if not cur.fetchone():
                return False

            # Remove links anteriores deste usuario.
            cur.execute("""
                DELETE FROM password_reset_tokens
                WHERE user_id = %s
            """, (user_id,))

            # Salva somente o hash do token.
            cur.execute("""
                INSERT INTO password_reset_tokens
                    (user_id, token_hash, expires_at)
                VALUES (%s, %s, %s)
            """, (
                user_id,
                token_hash,
                expires_at
            ))

    return True


# =========================================================
# REDEFINIR SENHA E INVALIDAR SESSOES ANTIGAS
# =========================================================

def consume_password_reset(token, new_password_hash):
    token_hash = hash_reset_token(token)

    with connect_reset_db() as conn:
        with conn.cursor() as cur:

            # O token precisa existir, nao estar usado
            # e ainda estar dentro do prazo de validade.
            cur.execute("""
                UPDATE password_reset_tokens
                SET used_at = NOW()
                WHERE token_hash = %s
                  AND used_at IS NULL
                  AND expires_at > NOW()
                RETURNING user_id
            """, (token_hash,))

            row = cur.fetchone()

            if not row:
                return False

            user_id = row[0]

            # Atualiza a senha e incrementa a versao
            # das sessoes na mesma transacao.
            cur.execute("""
                UPDATE nexus_users
                SET password_hash = %s,
                    session_version = session_version + 1,
                    updated_at = NOW()
                WHERE id = %s
                  AND is_active = TRUE
            """, (
                new_password_hash,
                user_id
            ))

            if cur.rowcount != 1:
                raise RuntimeError(
                    "Conta indisponivel para recuperacao."
                )

            # Invalida quaisquer outros links pendentes.
            cur.execute("""
                UPDATE password_reset_tokens
                SET used_at = NOW()
                WHERE user_id = %s
                  AND used_at IS NULL
            """, (user_id,))

    return True
