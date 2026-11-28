import os
import json
import urllib.request
import urllib.error

key = os.environ.get("RESEND_API_KEY", "").strip()
email = os.environ.get("NEXUS_TEST_EMAIL", "").strip()

if not key or not email:
    raise SystemExit("Configure RESEND_API_KEY e NEXUS_TEST_EMAIL.")

dados = {
    "from": "NEXUS 3.0 <onboarding@resend.dev>",
    "to": [email],
    "subject": "NEXUS 3.0 - Teste de email",
    "html": "<h2>NEXUS 3.0</h2><p>O sistema de emails esta funcionando!</p>"
}

req = urllib.request.Request(
    "https://api.resend.com/emails",
    data=json.dumps(dados).encode("utf-8"),
    headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "User-Agent": "NEXUS-3.0/1.0"
    },
    method="POST"
)

try:
    with urllib.request.urlopen(req, timeout=20) as resposta:
        print("SUCESSO! EMAIL ACEITO PELO RESEND!")
        print("STATUS:", resposta.status)

except urllib.error.HTTPError as erro:
    print("STATUS:", erro.code)
    corpo = erro.read().decode("utf-8", errors="replace")

    if corpo.strip().lower().startswith("error code:"):
        print("ERRO CLOUDFLARE:", corpo.strip()[:100])
    else:
        try:
            dados_erro = json.loads(corpo)
            print("TIPO:", dados_erro.get("name", "desconhecido"))
            mensagem = str(dados_erro.get("message", ""))
            print("MOTIVO:", mensagem.replace(email, "[EMAIL OCULTO]").replace(key, "[CHAVE OCULTA]"))
        except ValueError:
            print("Resposta inesperada do servidor.")
