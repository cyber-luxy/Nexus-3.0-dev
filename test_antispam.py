
"""Teste isolado do limitador de chat da NEXUS 3.0.

Não importa app.py, não conecta ao Neon e não chama o Groq.
Verifica a lógica de janela deslizante e a separação por usuário.
"""

from collections import defaultdict, deque

LIMIT = 10
WINDOW = 60

buckets = defaultdict(deque)


def allow(user_id, now):
    bucket = buckets[user_id]

    while bucket and now - bucket[0] >= WINDOW:
        bucket.popleft()

    if len(bucket) >= LIMIT:
        return False

    bucket.append(now)
    return True


def run():
    # TESTE 1: permitir 10 mensagens
    for i in range(10):
        assert allow(
            "usuario_a",
            float(i) / 10
        ), f"Falha no envio {i + 1}"

    # TESTE 2: bloquear a 11ª mensagem
    assert not allow(
        "usuario_a",
        1.0
    ), "O 11o envio deveria ser bloqueado"

    # TESTE 3: outro usuário deve conseguir enviar
    assert allow(
        "usuario_b",
        1.0
    ), "Usuarios distintos nao devem compartilhar o limite"

    # TESTE 4: liberar após 60 segundos
    assert allow(
        "usuario_a",
        60.0
    ), "O limite deveria liberar apos 60 segundos"

    print(
        "OK: 10 envios permitidos, 11o bloqueado, "
        "usuarios separados e janela renovada."
    )

    print(
        "OBS: teste da logica isolada; "
        "nao verifica a rota Flask nem multiplos processos."
    )


if __name__ == "__main__":
    run()
