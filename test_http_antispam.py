
"""
NEXUS 3.0 - TESTE HTTP ANTISPAM

Testa se as rotas do chat retornam HTTP 429.

Nao envia mensagens ao Groq.
Nao altera conversas.
Simula o bloqueio do limitador.
"""

import atexit
from unittest.mock import patch

# IMPORTANTE:
# O app.py deve ser importado primeiro porque carrega
# as configuracoes de ambiente da NEXUS.

import app as nexus
import database

# Fecha o pool quando o programa terminar normalmente.
atexit.register(database.close_pool)

flask_app = nexus.app
flask_app.config["TESTING"] = True

ROTAS = [
    "/api/chat",
    "/api/chat/stream",
]


def testar_antispam():

    print("=" * 45)
    print("NEXUS 3.0 - TESTE HTTP ANTISPAM")
    print("=" * 45)

    with flask_app.test_client() as client:

        # Simula uma sessao autenticada.
        with client.session_transaction() as session:
            session["user_id"] = "usuario_teste_antispam"

        for rota in ROTAS:

            # Forca o bloqueio sem executar a IA.
            with patch.object(
                nexus,
                "chat_rate_limited",
                return_value=True
            ):

                resposta = client.post(
                    rota,
                    json={
                        "message": "Teste de seguranca"
                    },
                    headers={
                        "Origin": "http://localhost"
                    }
                )

            print()
            print("ROTA:", rota)
            print("HTTP:", resposta.status_code)
            print(
                "RESPOSTA:",
                resposta.get_data(as_text=True)
            )

            assert resposta.status_code == 429, (
                f"ERRO: {rota} deveria retornar HTTP 429"
            )

            dados = resposta.get_json()

            assert dados and "error" in dados, (
                f"ERRO: {rota} nao retornou mensagem de erro"
            )

            print("RESULTADO: APROVADO")

    print()
    print("=" * 45)
    print("SUCESSO!")
    print("As duas rotas retornaram HTTP 429.")
    print("Nenhuma mensagem foi enviada ao Groq.")
    print("=" * 45)


if __name__ == "__main__":
    try:
        testar_antispam()
    finally:
        # Fecha explicitamente antes do Python encerrar.
        database.close_pool()
