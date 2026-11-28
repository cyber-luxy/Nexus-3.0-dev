import os
import uuid
import psycopg
from psycopg.rows import dict_row
from shared_rate_limit import create_table, consume_limit

url = os.environ.get("NEXUS_TEST_DATABASE_URL")

if not url:
    raise SystemExit(
        "ERRO: conexao de testes nao configurada!"
    )

print("NEXUS 3.0 - TESTE DO ANTISPAM")
print("----------------------------")

resposta = input(
    "Confirmou que a URL pertence a branch nexus-antispam-test? Digite SIM: "
)

if resposta.strip().upper() != "SIM":
    raise SystemExit("Teste cancelado por seguranca.")

usuario = str(uuid.uuid4())

with psycopg.connect(
    url,
    connect_timeout=15,
    row_factory=dict_row
) as conn:

    create_table(conn)

    resultados = []

    for numero in range(1, 12):
        permitido = consume_limit(
            conn,
            usuario,
            limit=10,
            window=60
        )

        resultados.append(permitido)

        estado = "PERMITIDA" if permitido else "BLOQUEADA"
        print(f"Mensagem {numero}: {estado}")

    if resultados == [True] * 10 + [False]:
        print("\nSUCESSO! ANTISPAM FUNCIONANDO!")
    else:
        print("\nFALHA! RESULTADO INESPERADO!")

    conn.rollback()
    print("Alteracoes do teste desfeitas.")

print("\nTESTE FINALIZADO!")
