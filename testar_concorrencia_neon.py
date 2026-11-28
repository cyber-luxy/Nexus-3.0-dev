import os
import uuid
from concurrent.futures import ThreadPoolExecutor
import psycopg
from psycopg.rows import dict_row

from shared_rate_limit import create_table, consume_limit

url = os.environ.get("NEXUS_TEST_DATABASE_URL")

if not url:
    raise SystemExit("ERRO: conexao de testes nao configurada!")

print("NEXUS 3.0 - TESTE DE CONCORRENCIA")

confirmacao = input(
    "Confirmou que a URL pertence a branch nexus-antispam-test? Digite SIM: "
)

if confirmacao.strip().upper() != "SIM":
    raise SystemExit("Teste cancelado.")

usuario = str(uuid.uuid4())

# Cria a tabela na branch de testes.
with psycopg.connect(url, connect_timeout=15) as conn:
    create_table(conn)

def enviar_mensagem(numero):
    # Cada mensagem usa uma conexao e transacao propria.
    with psycopg.connect(
        url,
        connect_timeout=15,
        row_factory=dict_row
    ) as conn:
        permitido = consume_limit(
            conn,
            usuario,
            limit=10,
            window=60
        )

    return numero, permitido

print("\nEnviando 20 mensagens simultaneas...\n")

with ThreadPoolExecutor(max_workers=20) as executor:
    resultados = list(executor.map(enviar_mensagem, range(1, 21)))

permitidas = sum(1 for _, ok in resultados if ok)
bloqueadas = sum(1 for _, ok in resultados if not ok)

for numero, permitido in resultados:
    estado = "PERMITIDA" if permitido else "BLOQUEADA"
    print(f"Mensagem {numero}: {estado}")

print("\nRESULTADO FINAL")
print("Permitidas:", permitidas)
print("Bloqueadas:", bloqueadas)

if permitidas == 10 and bloqueadas == 10:
    print("\nSUCESSO! ANTISPAM RESISTIU A CONCORRENCIA!")
else:
    print("\nFALHA! PRECISAMOS CORRIGIR O ANTISPAM!")

# Apaga somente o usuario ficticio deste teste.
with psycopg.connect(url, connect_timeout=15) as conn:
    conn.execute(
        "DELETE FROM chat_rate_limits WHERE user_id = %s",
        (usuario,)
    )

print("Dados do usuario ficticio removidos.")
