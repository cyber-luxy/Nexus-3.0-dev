import os
import uuid

import psycopg

from werkzeug.security import generate_password_hash, check_password_hash

from password_reset import generate_reset_token
from reset_database import create_password_reset, consume_password_reset


url = os.environ.get("NEXUS_TEST_DATABASE_URL", "").strip()

if not url:
    raise SystemExit("ERRO: banco de testes nao configurado.")

user_id = uuid.uuid4()
email = f"teste-reset-{user_id.hex[:12]}@example.invalid"

old_password = "SenhaAntigaTeste123!"
new_password = "SenhaNovaTeste456!"

print("INICIANDO TESTE DA RECUPERACAO...")

try:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO nexus_users
                    (id, username, email, password_hash)
                VALUES (%s, %s, %s, %s)
            """, (
                user_id,
                "Teste Recuperacao",
                email,
                generate_password_hash(old_password)
            ))

    token = generate_reset_token()

    create_password_reset(user_id, token)
    print("1. Token criado: OK")

    first_attempt = consume_password_reset(
        token,
        generate_password_hash(new_password)
    )
    print("2. Primeira recuperacao:", first_attempt)

    second_attempt = consume_password_reset(
        token,
        generate_password_hash("OutraSenhaTeste789!")
    )
    print("3. Token reutilizado:", second_attempt)

    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT password_hash
                FROM nexus_users
                WHERE id = %s
            """, (user_id,))

            row = cur.fetchone()

            if not row:
                raise RuntimeError("Usuario de teste nao encontrado.")

            password_hash = row[0]

            print(
                "4. Senha nova funciona:",
                check_password_hash(password_hash, new_password)
            )

            print(
                "5. Senha antiga rejeitada:",
                not check_password_hash(password_hash, old_password)
            )

finally:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM nexus_users
                WHERE id = %s
            """, (user_id,))

    print("6. Usuario temporario removido: OK")
