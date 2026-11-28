
import ast
from pathlib import Path
from unittest.mock import patch
from collections import defaultdict, deque

source = Path(__file__).with_name("app.py").read_text(
    encoding="utf-8-sig"
)

tree = ast.parse(source)

function = next(
    (
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "chat_rate_limited"
    ),
    None
)

if function is None:
    raise SystemExit(
        "ERRO: chat_rate_limited não encontrada no app.py"
    )

# Extrai somente a função real, sem iniciar Flask,
# conectar ao Neon ou chamar o Groq.
module = ast.Module(body=[function], type_ignores=[])

environment = {
    "time": __import__("time"),
    "_chat_buckets": defaultdict(deque),
    "CHAT_RATE_LIMIT": 10,
    "CHAT_RATE_WINDOW": 60,
    "current_user_id": lambda: "usuario_teste",
}

exec(compile(module, "app.py", "exec"), environment)

rate_limited = environment["chat_rate_limited"]

with patch.object(environment["time"], "monotonic", return_value=100.0):
    results = [rate_limited() for _ in range(11)]

assert results[:10] == [False] * 10, (
    "ERRO: as primeiras 10 mensagens deveriam ser permitidas"
)

assert results[10] is True, (
    "ERRO: a 11a mensagem deveria ser bloqueada"
)

environment["current_user_id"] = lambda: "outro_usuario"

with patch.object(environment["time"], "monotonic", return_value=100.0):
    assert rate_limited() is False, (
        "ERRO: outro usuario foi bloqueado"
    )

environment["current_user_id"] = lambda: "usuario_teste"

with patch.object(environment["time"], "monotonic", return_value=160.0):
    assert rate_limited() is False, (
        "ERRO: o limite nao foi renovado apos 60 segundos"
    )

print("OK: limitador real do app.py passou nos testes!")
print("10 mensagens permitidas")
print("11a mensagem bloqueada")
print("Usuarios separados")
print("Limite renovado apos 60 segundos")
