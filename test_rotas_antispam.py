
import ast
from pathlib import Path

arquivo = Path(__file__).with_name("app.py")
codigo = arquivo.read_text(encoding="utf-8-sig")
arvore = ast.parse(codigo)

rotas = {
    "chat": "/api/chat",
    "chat_stream": "/api/chat/stream",
}

erros = []

for nome, caminho in rotas.items():
    funcao = next(
        (
            node for node in arvore.body
            if isinstance(node, ast.FunctionDef)
            and node.name == nome
        ),
        None
    )

    if funcao is None:
        erros.append(f"Funcao {nome} nao encontrada")
        continue

    # Confere se a rota Flask corresponde ao esperado.
    rota_encontrada = False

    for decorator in funcao.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue

        if not isinstance(decorator.func, ast.Attribute):
            continue

        if decorator.func.attr != "post":
            continue

        if decorator.args:
            argumento = decorator.args[0]

            if (
                isinstance(argumento, ast.Constant)
                and argumento.value == caminho
            ):
                rota_encontrada = True

    if not rota_encontrada:
        erros.append(f"Rota incorreta: {nome}")
        continue

    # Confere se a funcao chama chat_rate_limited().
    chamadas = [
        node for node in ast.walk(funcao)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
    ]

    usa_limitador = any(
        chamada.func.id == "chat_rate_limited"
        for chamada in chamadas
    )

    if not usa_limitador:
        erros.append(
            f"{nome} nao chama chat_rate_limited()"
        )
        continue

    # Confere se existe retorno HTTP 429.
    tem_429 = any(
        isinstance(node, ast.Constant)
        and node.value == 429
        for node in ast.walk(funcao)
    )

    if not tem_429:
        erros.append(
            f"{nome} nao possui resposta HTTP 429"
        )
        continue

    print(f"OK: {caminho} possui protecao antispam")

if erros:
    print("\nFALHAS ENCONTRADAS:")

    for erro in erros:
        print("-", erro)

    raise SystemExit(1)

print("\nTESTE CONCLUIDO!")
print("As duas rotas possuem a protecao esperada.")
print("Nenhuma requisicao HTTP foi enviada.")
print("Nenhum dado foi alterado.")
