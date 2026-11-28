
from collections import deque

LIMITE = 10
JANELA = 60

def verificar_limite(historico, agora):
    # Remove tentativas com 60 segundos ou mais.
    while historico and agora - historico[0] >= JANELA:
        historico.popleft()

    # Bloqueia quando o limite foi atingido.
    if len(historico) >= LIMITE:
        return False

    historico.append(agora)
    return True


def executar_testes():
    historico = deque()

    # As primeiras 10 mensagens devem passar.
    for i in range(10):
        assert verificar_limite(historico, 100.0)

    # A 11a mensagem deve ser bloqueada.
    assert verificar_limite(historico, 100.0) is False

    # Antes dos 60 segundos, continua bloqueado.
    assert verificar_limite(historico, 159.9) is False

    # Aos 60 segundos, a janela e renovada.
    assert verificar_limite(historico, 160.0) is True

    print("OK: 10 mensagens permitidas")
    print("OK: 11a mensagem bloqueada")
    print("OK: bloqueio mantido durante 60 segundos")
    print("OK: janela renovada corretamente")
    print()
    print("TESTE DE LOGICA APROVADO!")


if __name__ == "__main__":
    executar_testes()
