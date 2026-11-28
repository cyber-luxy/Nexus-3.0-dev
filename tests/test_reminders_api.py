from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import app, database

app.config["TESTING"] = True

HEADERS = {
    "Origin": "http://localhost",
    "Referer": "http://localhost/",
}

def check(condition, message, response=None):
    if not condition:
        if response is not None:
            print("STATUS:", response.status_code)
            print("RESPOSTA:", response.get_data(as_text=True))
        raise AssertionError(message)
    print("[OK]", message)

owner = app.test_client()
other = app.test_client()
anonymous = app.test_client()

# IPs distintos para não confundir o teste com o limite
# de criação de sessões convidadas por endereço.
owner.environ_base["REMOTE_ADDR"] = "127.0.0.10"
other.environ_base["REMOTE_ADDR"] = "127.0.0.11"
anonymous.environ_base["REMOTE_ADDR"] = "127.0.0.12"

reminder_id = None

try:
    r1 = owner.post("/api/auth/guest", headers=HEADERS)
    check(r1.status_code == 201, "Criacao da primeira conta", r1)

    r2 = other.post("/api/auth/guest", headers=HEADERS)
    check(r2.status_code == 201, "Criacao da segunda conta", r2)

    due = (
        datetime.now(timezone.utc) + timedelta(hours=2)
    ).isoformat()

    created = owner.post(
        "/api/reminders",
        json={
            "content": "TESTE AUTOMATIZADO NEXUS",
            "due_at": due,
            "timezone": "America/Sao_Paulo",
        },
        headers=HEADERS,
    )
    check(created.status_code == 201, "Criacao de lembrete", created)

    data = created.get_json()
    reminder_id = str(data["id"])

    fetched = owner.get(f"/api/reminders/{reminder_id}")
    check(fetched.status_code == 200, "Consulta individual", fetched)

    listing = owner.get("/api/reminders")
    check(listing.status_code == 200, "Listagem", listing)
    check(
        any(str(item["id"]) == reminder_id for item in listing.get_json()),
        "Lembrete presente na listagem",
    )

    forbidden_get = other.get(f"/api/reminders/{reminder_id}")
    check(
        forbidden_get.status_code == 404,
        "Outra conta nao consegue consultar",
        forbidden_get,
    )

    forbidden_delete = other.delete(
        f"/api/reminders/{reminder_id}",
        headers=HEADERS,
    )
    check(
        forbidden_delete.status_code == 404,
        "Outra conta nao consegue cancelar",
        forbidden_delete,
    )

    cancelled = owner.delete(
        f"/api/reminders/{reminder_id}",
        headers=HEADERS,
    )
    check(cancelled.status_code == 200, "Proprietario consegue cancelar", cancelled)

    reminder_id = None

    repeated = owner.delete(
        f"/api/reminders/{data['id']}",
        headers=HEADERS,
    )
    check(repeated.status_code == 404, "Cancelamento repetido recusado", repeated)

    unauthenticated = anonymous.get("/api/reminders")
    check(
        unauthenticated.status_code == 401,
        "Acesso sem autenticacao bloqueado",
        unauthenticated,
    )

    print("\nTODOS OS TESTES DA API PASSARAM!")

finally:
    if reminder_id:
        try:
            owner.delete(
                f"/api/reminders/{reminder_id}",
                headers=HEADERS,
            )
        except Exception as exc:
            print("AVISO NA LIMPEZA:", repr(exc))

    try:
        database.pool.close()
        print("POOL DO BANCO FECHADO.")
    except Exception as exc:
        print("AVISO AO FECHAR POOL:", repr(exc))
