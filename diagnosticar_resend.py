import os
import json
import urllib.request
import urllib.error

key = os.environ.get("RESEND_API_KEY", "").strip()
email = os.environ.get("NEXUS_TEST_EMAIL", "").strip()

if not key or not email:
    raise SystemExit("ERRO: API Key ou email nao configurado.")

dados = {
    "from": "NEXUS <onboarding@resend.dev>",
    "to": [email],
    "subject": "Teste NEXUS 3.0",
    "html": "<h2>Teste de envio da NEXUS</h2>"
}

req = urllib.request.Request(
    "https://api.resend.com/emails",
    data=json.dumps(dados).encode("utf-8"),
    headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json"
    },
    method="POST"
)

try:
    with urllib.request.urlopen(req, timeout=20) as r:
        print("ENVIO ACEITO!")
        print("STATUS:", r.status)

except urllib.error.HTTPError as e:
    print("STATUS:", e.code)

    corpo = e.read().decode("utf-8", errors="replace")

    try:
        erro = json.loads(corpo)
        print("TIPO:", erro.get("name", "desconhecido"))

        mensagem = str(erro.get("message", ""))

        # Oculta dados sensiveis.
        mensagem = mensagem.replace(key, "[CHAVE OCULTA]")
        mensagem = mensagem.replace(email, "[EMAIL OCULTO]")

        print("MOTIVO:", mensagem)

    except ValueError:
        print("RESPOSTA: nao era JSON")
        print("Verifique as restricoes da conta no painel Resend.")

except Exception as e:
    print("ERRO DE CONEXAO:", type(e).__name__)
