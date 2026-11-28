import json
import os
import re
import time
import unicodedata
from collections import defaultdict, deque
from datetime import timedelta
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    session,
    send_file,
    stream_with_context,
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import HTTPException

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    if os.getenv("NEXUS_ENV") == "production":
        raise RuntimeError(
            "SECRET_KEY obrigatória em produção."
        )

    # Sem SECRET_KEY e fora de produção: chave aleatória guardada em .dev_secret_key
    # (fora do Git). Nunca mais um valor padrão conhecido por qualquer pessoa.
    _key_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".dev_secret_key")
    try:
        with open(_key_file, encoding="utf-8") as _f:
            SECRET_KEY = _f.read().strip()
    except OSError:
        SECRET_KEY = ""
    if len(SECRET_KEY) < 32:
        SECRET_KEY = os.urandom(32).hex()
        try:
            with open(_key_file, "w", encoding="utf-8") as _f:
                _f.write(SECRET_KEY)
        except OSError:
            pass

import database
from core.storage.media_store import media_store
from nexus_ai import MODEL, generate_reply, stream_reply
from core.reminders.parser import parse_reminder, parse_time_response

app = Flask(__name__)

# Atrás de um proxy/túnel, defina NEXUS_PROXY_HOPS=1 para o app enxergar o IP real
# do visitante (os limites por IP dependem disso). Sem proxy, deixe sem definir.
_proxy_hops = os.getenv("NEXUS_PROXY_HOPS", "0").strip()
if _proxy_hops.isdigit() and int(_proxy_hops) > 0:
    from werkzeug.middleware.proxy_fix import ProxyFix

    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=int(_proxy_hops),
        x_proto=int(_proxy_hops),
        x_host=int(_proxy_hops),
    )
app.config.update(
    SECRET_KEY=SECRET_KEY,
    MAX_CONTENT_LENGTH=12 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("NEXUS_ENV") == "production",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if os.getenv("NEXUS_ENV") == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=2592000")
    return response


@app.route("/.well-known/assetlinks.json")
def android_assetlinks():
    return app.send_static_file(".well-known/assetlinks.json")


database.init_db()

from urllib.parse import urlparse

@app.after_request
def protect_private_responses(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

@app.before_request
def protect_csrf():
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return

    origin = request.headers.get("Origin")

    if not origin:
        origin = request.headers.get("Referer")

    if not origin:
        return jsonify({
            "error": "Origem da requisição não identificada."
        }), 403

    source = urlparse(origin)
    target = urlparse(request.host_url)

    if (
        source.scheme != target.scheme
        or source.netloc != target.netloc
    ):
        return jsonify({
            "error": "Origem da requisição não permitida."
        }), 403

RATE_LIMIT_WINDOW = 60
RATE_LIMIT_MAX = int(os.getenv("NEXUS_RATE_LIMIT", "30"))
_rate_buckets = defaultdict(deque)

MEMORY_PATTERNS = [
    r"^\s*(?:voc?|voce|vc)\s+pode\s+(?:memorizar|guardar|salvar)\s+(?:isso|isto)?\s*[:?,.!-]*\s*(?:que\s+)?(.+)$",

    r"^\s*(?:nexus[,:\s]*)?(?:por favor\s+)?(?:me\s+)?(?:lembre|lembra|guarde|salve|memorize)\s+(?:que\s+)?(.+)$",
    r"^\s*(?:quero que voc? lembre|quero que voce lembre)\s+(?:que\s+)?(.+)$",
]


def serialize(value):
    if value is None:
        return None
    if isinstance(value, list):
        return [serialize(item) for item in value]
    if isinstance(value, tuple):
        return [serialize(item) for item in value]
    if isinstance(value, dict) or hasattr(value, "keys"):
        result = dict(value)
        for key, item in result.items():
            if hasattr(item, "isoformat"):
                result[key] = item.isoformat()
            else:
                result[key] = item
        return result
    return value


def json_line(payload):
    return json.dumps(
        payload,
        ensure_ascii=False,
        default=str,
    ) + "\n"



def current_user_id():
    user_id = session.get("user_id")

    if not user_id:
        return None

    user = database.get_user(user_id)

    if not user or not user["is_active"]:
        session.clear()
        return None

    saved_version = session.get("session_version", 0)
    current_version = user["session_version"]

    if saved_version != current_version:
        session.clear()
        return None

    return user_id


def current_user():
    user_id = current_user_id()

    if not user_id:
        return None

    return database.get_public_user(user_id)


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user_id():
            return jsonify({
                "error": "Sua sessão expirou. Faça login novamente."
            }), 401

        return fn(*args, **kwargs)

    return wrapper



# ---------------------------------------------------------
# Limites extras de segurança (em memória, por processo)
# ---------------------------------------------------------
from collections import defaultdict as _defaultdict, deque as _deque

_security_buckets = _defaultdict(_deque)
_DUMMY_PASSWORD_HASH = generate_password_hash(
    "nexus-dummy-password", method="pbkdf2:sha256:100000"
)


def security_throttled(key, max_hits, window_seconds, record=True):
    """True quando 'key' já passou de max_hits dentro da janela."""
    now = time.monotonic()

    if len(_security_buckets) > 5000:
        for old_key in [
            k for k, v in _security_buckets.items()
            if not v or now - v[-1] > 86400
        ]:
            del _security_buckets[old_key]

    bucket = _security_buckets[key]
    while bucket and now - bucket[0] > window_seconds:
        bucket.popleft()

    if len(bucket) >= max_hits:
        return True

    if record:
        bucket.append(now)

    return False


# ---------------------------------------------------------
# Senhas em PBKDF2: verificado igual no Render e no Cloudflare Worker
# ---------------------------------------------------------
PW_METHOD = "pbkdf2:sha256:100000"


def hash_password(password):
    return generate_password_hash(password, method=PW_METHOD)


def _upgrade_password_hash(user, password):
    """ApÃ³s um login correto, troca hash scrypt antigo por PBKDF2."""
    try:
        stored = str(user["password_hash"])
        if stored.startswith("pbkdf2:sha256:"):
            try:
                if int(stored.split("$", 1)[0].split(":")[2]) <= 100000:
                    return
            except (IndexError, ValueError):
                pass

        from reset_database import connect_reset_db

        with connect_reset_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE nexus_users SET password_hash = %s, "
                    "updated_at = NOW() WHERE id = %s",
                    (hash_password(password), user["id"]),
                )
    except Exception:
        app.logger.exception("[NEXUS AUTH] NÃ£o foi possÃ­vel migrar o hash da senha")


def client_ip():
    return request.remote_addr or "unknown"


def rate_limited():
    ip = request.remote_addr or "unknown"
    key = (request.endpoint or "unknown", ip)

    now = time.monotonic()
    bucket = _rate_buckets[key]

    while bucket and now - bucket[0] > RATE_LIMIT_WINDOW:
        bucket.popleft()

    if len(bucket) >= RATE_LIMIT_MAX:
        return True

    bucket.append(now)
    return False


CHAT_RATE_LIMIT = 10
CHAT_RATE_WINDOW = 60

_chat_buckets = defaultdict(deque)


def chat_rate_limited():
    user_id = current_user_id()

    if not user_id:
        return True

    now = time.monotonic()
    bucket = _chat_buckets[user_id]

    while bucket and now - bucket[0] >= CHAT_RATE_WINDOW:
        bucket.popleft()

    if len(bucket) >= CHAT_RATE_LIMIT:
        return True

    bucket.append(now)
    return False


def explicit_memory_request(text):
    text = (text or "").strip()
    for pattern in MEMORY_PATTERNS:
        match = re.match(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            content = match.group(1).strip()
            if len(content) >= 2:
                return content
    return None




def confirms_memory(text):
    """Verifica se o usuário confirmou uma sugestão de memória."""
    text = (text or "").strip().lower()

    confirmations = {
        "sim",
        "sim!",
        "pode salvar",
        "pode guardar",
        "salva",
        "guarda",
        "claro",
        "pode sim",
    }

    return text in confirmations


def declines_memory(text):
    """Reconhece quando o usuário não quer salvar uma memória."""
    text = (text or "").strip().lower()

    refusals = {
        "não",
        "nao",
        "não!",
        "nao!",
        "não precisa",
        "nao precisa",
        "deixa pra lá",
        "deixa pra la",
        "melhor não",
        "melhor nao",
        "não salve",
        "nao salve",
    }

    return text in refusals



def set_pending_memory(content, conversation_id=None):
    """Guarda uma sugestão vinculada à conversa."""
    content = str(content or "").strip()

    if not content:
        return False

    session["pending_memory"] = {
        "content": content[:300],
        "conversation_id": str(conversation_id or ""),
        "created_at": time.time(),
    }
    session.modified = True
    return True



def get_pending_memory(conversation_id=None):
    """Recupera uma sugestão válida da conversa atual."""
    pending = session.get("pending_memory")

    if not isinstance(pending, dict):
        return None

    if time.time() - pending.get("created_at", 0) > 600:
        clear_pending_memory()
        return None

    if conversation_id is not None:
        if pending.get("conversation_id") != str(conversation_id):
            return None

    return pending.get("content")



def clear_pending_memory():
    """Descarta a sugestão após confirmação ou recusa."""
    session.pop("pending_memory", None)
    session.modified = True




def title_from_message(message):
    value = re.sub(r"\s+", " ", (message or "").strip())
    return value[:60] if value else "Nova conversa"


def prepare_conversation(user_id, conversation_id=None, project_id=None):
    conversation = None

    if conversation_id:
        conversation = database.get_conversation(
            conversation_id,
            user_id,
        )

    if not conversation:
        conversation = database.create_conversation(
            user_id,
            "Nova conversa",
            project_id,
        )

    return conversation, str(conversation["id"])






def detect_memory_candidate(message):
    """Identifica preferências e projetos não sensíveis."""
    message = re.sub(r"\s+", " ", str(message or "")).strip()

    if not 12 <= len(message) <= 300:
        return None

    normalized = message.casefold()

    sensitive_terms = [
        "senha", "password", "token", "api key",
        "chave secreta", "cpf", "rg", "cartão",
        "cartao", "cvv", "pix", "endereço",
        "endereco", "telefone", "diagnóstico",
        "diagnostico", "doença", "doenca",
        "depressão", "depressao", "suicídio",
        "suicidio", "automutila??o", "automutilacao",
        "religião", "religiao", "sexualidade",
        "partido político", "partido politico",
    ]

    if any(term in normalized for term in sensitive_terms):
        return None

    patterns = [
        r"^(?:eu\s+)?(?:estou|t?|to)\s+(?:criando|desenvolvendo|fazendo|construindo)\s+.+",
        r"^(?:eu\s+)?(?:trabalho|estudo)\s+(?:com|em|na|no)\s+.+",
        r"^(?:eu\s+)?(?:gosto|adoro|prefiro)\s+(?:de |do |da )?.+",
        r"^(?:meu|minha|meus|minhas)\s+(?:projeto|projetos|jogo|jogos)\s+.+",
    ]

    if any(re.match(pattern, message, re.IGNORECASE) for pattern in patterns):
        return message

    return None


def handle_pending_memory(user_id, message, conversation_id):
    """Processa a confirmação da memória da conversa atual."""
    pending = get_pending_memory(conversation_id)


    if not pending:
        return None

    if confirms_memory(message):
        memory = database.add_memory(
            user_id,
            pending,
            category="general",
            importance=3,
        )
        clear_pending_memory()
        return {
            "reply": "Prontinho! Guardei essa informação na minha memória. 🧠💜",
            "memory": memory,
        }

    if declines_memory(message):
        clear_pending_memory()
        return {
            "reply": "Tudo bem! Não vou guardar essa informação. 💜",
            "memory": None,
        }

    # Se o usuário mudar de assunto, descartamos a sugestão.
    clear_pending_memory()
    return None

def chat_context(user_id, conversation_id, message):
    history = database.get_messages(
        conversation_id,
        user_id,
        limit=16,
    )

    memories = database.search_relevant_memories(
        user_id,
        message,
        limit=8,
    )

    conversation = database.get_conversation(
        conversation_id,
        user_id,
    )

    project = None
    if conversation and conversation.get("project_id"):
        project = database.get_project(
            conversation["project_id"],
            user_id,
        )

    return history, memories, project


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/status")
def status():
    db_ok = database.check_database()
    return jsonify({
        "ok": db_ok,
        "name": "NEXUS",
        "version": "3.0.0",
        "model": MODEL,
        "database": "online" if db_ok else "offline",
        "streaming": True,
        "authenticated": bool(current_user_id()),
        "user": serialize(current_user()),
    })


# =========================================================
# AUTH
# =========================================================

@app.get("/api/auth/me")
def auth_me():
    user = current_user()
    return jsonify({
        "authenticated": bool(user),
        "user": serialize(user),
    })


@app.post("/api/auth/register")
def auth_register():
    if rate_limited():
        return jsonify({
            "error": "Muitas tentativas de cadastro. Aguarde um minuto."
        }), 429
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    if len(username) < 2:
        return jsonify({"error": "Nome muito curto."}), 400
    if "@" not in email or len(email) > 255:
        return jsonify({"error": "E-mail inválido."}), 400
    if len(password) < 8:
        return jsonify({"error": "A senha precisa ter pelo menos 8 caracteres."}), 400
    try:
        existing_user = database.get_user_by_email(email)

    except Exception:
        app.logger.exception(
            "[NEXUS AUTH] Falha ao consultar usuário no cadastro"
        )

        return jsonify({
            "error": "Banco de dados temporariamente indisponível. Tente novamente."
        }), 503

    if existing_user:
        return jsonify({
            "error": "Esse e-mail já está cadastrado."
        }), 409

    first_user = False

    try:
        user = database.create_user(
            username=username,
            email=email,
            password_hash=hash_password(password),
            is_admin=first_user,
        )
    except Exception as exc:
        app.logger.exception("Erro ao criar usuário")
        return jsonify({"error": "Não foi possível criar a conta."}), 500

    session.clear()
    session["user_id"] = str(user["id"])
    session["session_version"] = int(
        database.get_user(str(user["id"]))["session_version"]
    )
    session.permanent = True

    if first_user:
        database.claim_legacy_data(str(user["id"]))

    return jsonify({
        "ok": True,
        "user": serialize(database.get_public_user(str(user["id"]))),
    }), 201


@app.post("/api/auth/login")
def auth_login():
    if rate_limited():
        return jsonify({
            "error": "Muitas tentativas. Aguarde um minuto."
        }), 429

    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    if len(password) > 128:
        return jsonify({
            "error": "Senha inválida."
        }), 400

    if security_throttled(("login-fail", email), 8, 900, record=False):
        return jsonify({
            "error": "Muitas tentativas para esta conta. Aguarde alguns minutos."
        }), 429

    try:
        user = database.get_user_by_email(email)

    except Exception:
        app.logger.exception(
            "[NEXUS AUTH] Falha ao consultar usuário no login"
        )
        return jsonify({
            "error": "Banco de dados temporariamente indisponível. Tente novamente."
        }), 503

    if not user:
        # Gasta o mesmo tempo de uma senha real, para não revelar quais e-mails existem.
        check_password_hash(_DUMMY_PASSWORD_HASH, password)

    if (
        not user
        or not user["is_active"]
        or not check_password_hash(user["password_hash"], password)
    ):
        security_throttled(("login-fail", email), 8, 900)
        return jsonify({
            "error": "E-mail ou senha incorretos."
        }), 401

    try:
        database.touch_user_login(str(user["id"]))
        public_user = database.get_public_user(str(user["id"]))

    except Exception:
        app.logger.exception(
            "[NEXUS AUTH] Falha ao finalizar login"
        )
        return jsonify({
            "error": "Banco de dados temporariamente indisponível. Tente novamente."
        }), 503

    _upgrade_password_hash(user, password)
    _security_buckets.pop(("login-fail", email), None)

    session.clear()
    session["user_id"] = str(user["id"])
    session["session_version"] = int(
        database.get_user(str(user["id"]))["session_version"]
    )
    session.permanent = True


    return jsonify({
        "ok": True,
        "user": serialize(public_user)
    })


# =========================================================
# RECUPERACAO DE SENHA - TESTES
# =========================================================



@app.route("/api/auth/guest", methods=["POST"])
def auth_guest():
    if rate_limited():
        return jsonify({
            "error": "Muitas tentativas. Aguarde um minuto."
        }), 429

    if security_throttled(("guest", client_ip()), 5, 3600):
        return jsonify({
            "error": "Muitos acessos como visitante deste dispositivo. Tente mais tarde ou crie uma conta."
        }), 429

    try:
        guest = database.create_guest_user(
            password_hash=generate_password_hash(
                os.urandom(32).hex(),
                method="pbkdf2:sha256:1000",
            ),
            ttl_hours=24,
        )

        session.clear()
        session["user_id"] = str(guest["id"])
        session["session_version"] = int(
            guest["session_version"]
        )
        session["is_guest"] = True
        session.permanent = True

        try:
            from core.billing import service as billing

            billing.set_subscription(str(guest["id"]), "guest", provider="guest")
        except Exception:
            app.logger.exception("[BILLING] Não foi possível aplicar o plano Visitante.")

        public_user = database.get_public_user(
            str(guest["id"])
        )

        return jsonify({
            "ok": True,
            "guest": True,
            "expires_in_hours": 24,
            "user": serialize(public_user),
        }), 201

    except Exception:
        app.logger.exception(
            "[NEXUS AUTH] Falha ao criar sessão de visitante."
        )

        return jsonify({
            "error": "Não foi possível entrar como visitante. Tente novamente."
        }), 503


def _process_password_reset(email):
    """Roda em segundo plano, para o tempo de resposta ser igual com ou sem conta."""
    from password_reset import generate_reset_token
    from reset_database import create_password_reset
    from reset_email import send_password_reset_email

    try:
        base_url = os.environ.get("NEXUS_PUBLIC_URL", "").rstrip("/")

        if not base_url or not base_url.startswith(
            ("https://", "http://127.0.0.1:")
        ):
            app.logger.error("NEXUS_PUBLIC_URL inválida.")
            return

        user = database.get_user_by_email(email)

        if user and user["is_active"]:
            token = generate_reset_token()

            if create_password_reset(str(user["id"]), token):
                reset_url = base_url + "/?reset_token=" + token
                send_password_reset_email(email, reset_url)

    except Exception:
        app.logger.exception("Falha interna na recuperação de senha")


@app.post("/api/auth/forgot-password")
def forgot_password():
    import threading

    if rate_limited():
        return jsonify({
            "error": "Muitas tentativas. Aguarde um minuto."
        }), 429

    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()

    if not email or "@" not in email or len(email) > 255:
        return jsonify({"error": "E-mail inválido."}), 400

    message = {
        "ok": True,
        "message": "Se o e-mail estiver cadastrado, enviaremos um link de recuperação."
    }

    # Evita usar o seu site para lotar a caixa de e-mail de outra pessoa.
    if not security_throttled(("forgot", email), 3, 3600):
        threading.Thread(
            target=_process_password_reset,
            args=(email,),
            daemon=True,
        ).start()

    return jsonify(message)


@app.post("/api/auth/reset-password")
def reset_password():
    from reset_database import consume_password_reset

    if rate_limited():
        return jsonify({
            "error": "Muitas tentativas. Aguarde um minuto."
        }), 429

    data = request.get_json(silent=True) or {}

    token = str(data.get("token") or "").strip()
    password = str(data.get("password") or "")

    if not token or len(token) > 256:
        return jsonify({"error": "Link inválido."}), 400

    if len(password) < 8 or len(password) > 128:
        return jsonify({
            "error": "A senha deve ter entre 8 e 128 caracteres."
        }), 400

    try:
        changed = consume_password_reset(
            token,
            hash_password(password)
        )

    except Exception:
        app.logger.exception("Falha ao redefinir senha")
        return jsonify({
            "error": "Recuperação temporariamente indisponível."
        }), 503

    if not changed:
        return jsonify({
            "error": "Link inválido, expirado ou já utilizado."
        }), 400

    session.clear()

    return jsonify({
        "ok": True,
        "message": "Senha alterada com sucesso."
    })


@app.post("/api/auth/logout")
def auth_logout():
    session.clear()
    return jsonify({"ok": True})


# =========================================================
# MIDIAS
# =========================================================

@app.get("/api/media/<media_id>")
@login_required
def get_media_route(media_id):
    user_id = current_user_id()

    media = media_store.get(media_id, user_id)

    if not media:
        return jsonify({"error": "Mídia não encontrada."}), 404

    metadata = media["metadata"]

    conversation = database.get_conversation(
        metadata.get("conversation_id"),
        user_id,
    )

    if not conversation:
        return jsonify({"error": "Mídia não encontrada."}), 404

    response = send_file(
        media["path"],
        mimetype=metadata["mime_type"],
        as_attachment=False,
        conditional=True,
        max_age=0,
    )

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"

    return response


# =========================================================
# CONVERSAS
# =========================================================

@app.get("/api/conversations")
@login_required
def conversations():
    return jsonify(serialize(
        database.list_conversations(current_user_id())
    ))


@app.post("/api/conversations")
@login_required
def create_conversation_route():
    data = request.get_json(silent=True) or {}
    row = database.create_conversation(
        current_user_id(),
        data.get("title") or "Nova conversa",
        data.get("project_id"),
    )
    return jsonify(serialize(row)), 201


@app.patch("/api/conversations/<conversation_id>")
@login_required
def rename_conversation_route(conversation_id):
    data = request.get_json(silent=True) or {}
    row = database.rename_conversation(
        conversation_id,
        current_user_id(),
        data.get("title"),
    )
    if not row:
        return jsonify({"error": "Conversa não encontrada."}), 404
    return jsonify(serialize(row))


@app.delete("/api/conversations/<conversation_id>")
@login_required
def delete_conversation_route(conversation_id):
    ok = database.delete_conversation(
        conversation_id,
        current_user_id(),
    )
    return jsonify({"ok": ok}), (200 if ok else 404)


@app.get("/api/conversations/<conversation_id>/messages")
@login_required
def conversation_messages(conversation_id):
    if not database.get_conversation(conversation_id, current_user_id()):
        return jsonify({"error": "Conversa não encontrada."}), 404

    rows = database.get_messages(
        conversation_id,
        current_user_id(),
        limit=200,
    )
    return jsonify(serialize(rows))


@app.get("/api/conversations/search")
@login_required
def search_conversations_route():
    query = request.args.get("q", "")
    return jsonify(serialize(
        database.search_conversations(
            current_user_id(),
            query,
        )
    ))


# =========================================================
# MEMÓRIAS
# =========================================================

@app.get("/api/memories")
@login_required
def memories():
    return jsonify(serialize(
        database.list_memories(current_user_id())
    ))


@app.post("/api/memories")
@login_required
def create_memory():
    data = request.get_json(silent=True) or {}
    try:
        row = database.add_memory(
            current_user_id(),
            data.get("content"),
            data.get("category", "general"),
            data.get("importance", 3),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(serialize(row)), 201


@app.patch("/api/memories/<memory_id>")
@login_required
def edit_memory(memory_id):
    data = request.get_json(silent=True) or {}
    row = database.update_memory(
        memory_id,
        current_user_id(),
        data.get("content"),
        data.get("category"),
        data.get("importance"),
    )
    if not row:
        return jsonify({"error": "Memória não encontrada."}), 404
    return jsonify(serialize(row))


@app.delete("/api/memories/<memory_id>")
@login_required
def remove_memory(memory_id):
    ok = database.delete_memory(
        memory_id,
        current_user_id(),
    )
    return jsonify({"ok": ok}), (200 if ok else 404)



# =========================================================
# PLANOS E LIMITES (MONETIZAÇÃO)
# =========================================================

from core.billing.routes import init_billing  # noqa: E402

init_billing(app, login_required, current_user_id)


# =========================================================
# LEMBRETES
# =========================================================

@app.get("/api/reminders")
@login_required
def reminders():
    limit = request.args.get("limit", 100, type=int)
    limit = max(1, min(limit, 200))

    rows = database.list_reminders(
        current_user_id(),
        limit=limit,
    )
    return jsonify(serialize(rows))


@app.get("/api/reminders/<reminder_id>")
@login_required
def get_reminder(reminder_id):
    import uuid

    try:
        reminder_id = str(uuid.UUID(reminder_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"error": "ID de lembrete inválido."}), 400

    row = database.get_reminder(
        reminder_id,
        current_user_id(),
    )

    if row is not None:
        return jsonify(serialize(row))

    return jsonify({"error": "Lembrete não encontrado."}), 404


@app.post("/api/reminders/due")
@login_required
def claim_due_reminders_route():
    user_id = current_user_id()
    # Reservas nunca confirmadas (aba fechada, rede caiu) voltam para a fila.
    database.recover_user_stale_reminders(user_id, minutes=2)
    rows = database.claim_due_reminders(user_id, limit=20)
    # A entrega só vira "delivered" quando o navegador confirma em /<id>/ack.
    return jsonify(serialize(rows))


@app.post("/api/reminders/<reminder_id>/ack")
@login_required
def ack_reminder_route(reminder_id):
    import uuid

    try:
        reminder_id = str(uuid.UUID(reminder_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"error": "ID de lembrete inválido."}), 400

    ok = database.mark_reminder_delivered(reminder_id, current_user_id())
    return jsonify({"ok": ok})


@app.patch("/api/reminders/<reminder_id>")
@login_required
def update_reminder_route(reminder_id):
    import uuid
    from datetime import datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        reminder_id = str(uuid.UUID(reminder_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"error": "ID de lembrete inválido."}), 400

    data = request.get_json(silent=True) or {}

    content = str(data.get("content") or "").strip()
    due_value = data.get("due_at")
    timezone_name = str(
        data.get("timezone") or "America/Sao_Paulo"
    ).strip()

    if not content:
        return jsonify({"error": "Informe o conteúdo do lembrete."}), 400

    if len(content) > 500:
        return jsonify({"error": "O limite é de 500 caracteres."}), 400

    try:
        tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        return jsonify({"error": "Fuso horário inválido."}), 400

    try:
        if not isinstance(due_value, str):
            raise ValueError("Data ausente.")

        due_at = datetime.fromisoformat(
            due_value.replace("Z", "+00:00")
        )

        if due_at.tzinfo is None:
            due_at = due_at.replace(tzinfo=tz)

        row = database.update_reminder(
            reminder_id,
            current_user_id(),
            content,
            due_at,
            timezone_name,
        )

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not row:
        return jsonify({
            "error": "Lembrete não encontrado ou já não está pendente."
        }), 404

    return jsonify(serialize(row))


@app.post("/api/reminders")
@login_required
def create_reminder_route():
    from datetime import datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    data = request.get_json(silent=True) or {}

    content = str(data.get("content") or "").strip()
    due_value = data.get("due_at")
    timezone_name = str(
        data.get("timezone") or "America/Sao_Paulo"
    ).strip()

    if not content:
        return jsonify({"error": "Informe o conteúdo do lembrete."}), 400

    if len(content) > 500:
        return jsonify({"error": "O limite é de 500 caracteres."}), 400

    try:
        tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        return jsonify({"error": "Fuso horário inválido."}), 400

    try:
        if not isinstance(due_value, str):
            raise ValueError("Data ausente.")

        due_at = datetime.fromisoformat(
            due_value.replace("Z", "+00:00")
        )

        if due_at.tzinfo is None:
            due_at = due_at.replace(tzinfo=tz)

        row = database.create_reminder(
            current_user_id(),
            content,
            due_at,
            timezone_name,
        )

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(serialize(row)), 201


@app.delete("/api/reminders/<reminder_id>")
@login_required
def remove_reminder(reminder_id):
    import uuid

    try:
        reminder_id = str(uuid.UUID(reminder_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"error": "ID de lembrete inválido."}), 400

    ok = database.cancel_reminder(
        reminder_id,
        current_user_id(),
    )

    if not ok:
        return jsonify({
            "error": "Lembrete não encontrado ou não está pendente."
        }), 404

    return jsonify({"ok": True, "status": "cancelled"})


# =========================================================
# PROJETOS
# =========================================================

@app.get("/api/projects")
@login_required
def projects():
    return jsonify(serialize(
        database.list_projects(current_user_id())
    ))


@app.post("/api/projects")
@login_required
def create_project():
    data = request.get_json(silent=True) or {}
    try:
        row = database.create_project(
            current_user_id(),
            data.get("name"),
            data.get("description", ""),
            data.get("instructions", ""),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(serialize(row)), 201


@app.patch("/api/projects/<project_id>")
@login_required
def update_project(project_id):
    data = request.get_json(silent=True) or {}
    row = database.update_project(
        project_id,
        current_user_id(),
        data.get("name"),
        data.get("description", ""),
        data.get("instructions", ""),
    )
    if not row:
        return jsonify({"error": "Projeto não encontrado."}), 404
    return jsonify(serialize(row))


@app.delete("/api/projects/<project_id>")
@login_required
def delete_project(project_id):
    ok = database.delete_project(
        project_id,
        current_user_id(),
    )
    return jsonify({"ok": ok}), (200 if ok else 404)


# =========================================================
# MENSAGENS: EDITAR
# =========================================================

@app.patch("/api/messages/<int:message_id>")
@login_required
def edit_message(message_id):
    data = request.get_json(silent=True) or {}
    row = database.edit_message(
        message_id,
        current_user_id(),
        data.get("content"),
    )
    if not row:
        return jsonify({"error": "Mensagem não encontrada."}), 404
    return jsonify(serialize(row))


# =========================================================
# CHAT NORMAL
# =========================================================

def handle_reminder_message(user_id, conversation_id, message):
    from core.reminders.parser import (
        parse_reminder,
        parse_time_response,
    )

    text = str(message or "").strip()
    if not text:
        return None

    # Um novo pedido tem prioridade sobre um rascunho anterior.
    parsed = parse_reminder(text)

    if parsed is not None:
        status = parsed.get("status")

        if status == "ready":
            reminder = database.create_reminder(
                user_id,
                parsed["content"],
                parsed["due_at"],
                parsed.get("timezone", "America/Sao_Paulo"),
            )
            due = parsed["due_at"]
            reply = (
                f"Pronto! Lembrete salvo: **{parsed['content']}**.\n"
                f"Data: **{due.strftime('%d/%m/%Y às %H:%M')}**."
            )
            return {"reply": reply, "reminder": reminder}

        if status == "needs_time":
            database.save_reminder_draft(
                user_id,
                conversation_id,
                parsed["content"],
                parsed["due_at"].date(),
                parsed.get("timezone", "America/Sao_Paulo"),
            )
            return {
                "reply": parsed.get(
                    "message",
                    "Que horário devo colocar nesse lembrete?"
                ),
                "reminder": None,
            }

        return {
            "reply": parsed.get(
                "message",
                "Não consegui entender a data desse lembrete. Pode reformular?"
            ),
            "reminder": None,
        }

    # Sem um novo pedido, verificar se existe um horário pendente.
    draft = database.get_reminder_draft(user_id, conversation_id)
    if not draft:
        return None

    normalized = unicodedata.normalize("NFD", text.casefold())
    normalized = "".join(
        char for char in normalized
        if unicodedata.category(char) != "Mn"
    )

    if normalized in {
        "cancelar", "cancela", "deixa pra la",
        "deixa", "esquece", "nao quero"
    }:
        database.delete_reminder_draft(user_id, conversation_id)
        return {
            "reply": "Tudo certo! Cancelei esse rascunho de lembrete.",
            "reminder": None,
        }

    parsed_time = parse_time_response(
        text,
        draft["due_date"],
        timezone_name=draft["timezone"],
    )

    if parsed_time.get("status") == "ready":
        reminder = database.create_reminder(
            user_id,
            draft["content"],
            parsed_time["due_at"],
            parsed_time.get("timezone", draft["timezone"]),
        )
        database.delete_reminder_draft(user_id, conversation_id)

        due = parsed_time["due_at"]
        reply = (
            f"Pronto! Lembrete salvo: **{draft['content']}**.\n"
            f"Data: **{due.strftime('%d/%m/%Y às %H:%M')}**."
        )
        return {"reply": reply, "reminder": reminder}

    # Só interceptar respostas que parecem ser tentativas de informar horário.
    looks_like_time = bool(re.fullmatch(
        r"\s*(?:as?\s*)?\d{1,2}(?::\d{2})?\s*h?"
        r"(?:\s*(?:da\s+manha|da\s+tarde|da\s+noite|manha|tarde|noite))?\s*",
        normalized,
    ))

    if looks_like_time:
        return {
            "reply": "Não consegui interpretar esse horário. Tente, por exemplo, **15h**, **8 da manhã** ou **3 da tarde**.",
            "reminder": None,
        }

    # Mensagens comuns não são capturadas pelo rascunho.
    return None


def reminder_stream_response(conversation_id, result):
    reply = result["reply"]
    reminder = result.get("reminder")

    def generate():
        yield json_line({
            "type": "start",
            "conversation_id": conversation_id,
        })
        yield json_line({
            "type": "delta",
            "text": reply,
        })

        if reminder is not None:
            yield json_line({
                "type": "reminder_saved",
                "reminder": serialize(reminder),
            })

        yield json_line({
            "type": "done",
            "conversation_id": conversation_id,
        })

    return Response(
        stream_with_context(generate()),
        content_type="application/x-ndjson; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@login_required
def chat():
    if chat_rate_limited():
        return jsonify({"error": "Muitas mensagens. Aguarde um pouco."}), 429

    data = request.get_json(silent=True) or {}
    user_id = current_user_id()
    conversation, conversation_id = prepare_conversation(
        user_id,
        data.get("conversation_id"),
        data.get("project_id"),
    )

    message = str(data.get("message") or "").strip()
    image_data = data.get("image")
    device = data.get("device") or {}

    if not message and not image_data:
        return jsonify({"error": "Mensagem vazia."}), 400




    reminder_result = handle_reminder_message(
        user_id, conversation_id, message
    )

    if reminder_result is not None:
        reply = reminder_result["reply"]
        database.add_message(
            conversation_id, user_id, "user", message
        )
        database.add_message(
            conversation_id, user_id, "assistant", reply
        )

        if conversation["title"] == "Nova conversa":
            database.rename_conversation(
                conversation_id,
                user_id,
                title_from_message(message),
            )

        response_data = {
            "reply": reply,
            "conversation_id": conversation_id,
        }

        if reminder_result.get("reminder") is not None:
            response_data["reminder_saved"] = serialize(
                reminder_result["reminder"]
            )

        return jsonify(response_data)

    pending_result = handle_pending_memory(
        user_id, message, conversation_id
    )


    if pending_result is not None:
        reply = pending_result["reply"]

        database.add_message(
            conversation_id, user_id, "user", message
        )
        database.add_message(
            conversation_id, user_id, "assistant", reply
        )

        return jsonify({
            "reply": reply,
            "conversation_id": conversation_id,
            "memory_saved": serialize(pending_result["memory"]),
        })


    memory_text = explicit_memory_request(message)
    if memory_text:
        memory = database.add_memory(user_id, memory_text)
        database.add_message(conversation_id, user_id, "user", message)
        reply = "Pronto — salvei isso na minha memória permanente. 🧠"
        database.add_message(conversation_id, user_id, "assistant", reply)

        if conversation["title"] == "Nova conversa":
            database.rename_conversation(
                conversation_id,
                user_id,
                "Memória: " + memory_text[:45],
            )

        return jsonify({
            "reply": reply,
            "conversation_id": conversation_id,
            "memory_saved": serialize(memory),
        })

    history, memories_rows, project = chat_context(
        user_id,
        conversation_id,
        message,
    )

    started = time.perf_counter()

    try:
        reply = generate_reply(
            user_message=message,
            history=history,
            memories=memories_rows,
            device=device,
            image_data=image_data,
            project=project,
        )
    except Exception as exc:
        database.record_usage(
            user_id=user_id,
            conversation_id=conversation_id,
            event_type="chat",
            model=MODEL,
            duration_ms=int((time.perf_counter() - started) * 1000),
            success=False,
            error_type=type(exc).__name__,
        )
        app.logger.exception("Erro Gemini")
        return jsonify({
            "error": "A Nexus não conseguiu concluir a resposta.",
            "details": str(exc)[:300],
        }), 502


    candidate = detect_memory_candidate(message)

    if candidate and not get_pending_memory(conversation_id):
        existing_memories = database.list_memories(user_id)

        already_saved = any(
            str(memory["content"]).strip().casefold()
            == candidate.casefold()
            for memory in existing_memories
        )

        if not already_saved:
            set_pending_memory(candidate, conversation_id)
            reply += (
                "\n\n🧠 Quer que eu guarde essa informação "
                "para nossas próximas conversas? "
                "Responda sim ou não."
            )

    duration_ms = int((time.perf_counter() - started) * 1000)

    database.add_message(
        conversation_id,
        user_id,
        "user",
        message or "[Imagem enviada]",
    )
    database.add_message(
        conversation_id,
        user_id,
        "assistant",
        reply,
        model=MODEL,
        latency_ms=duration_ms,
    )

    if conversation["title"] == "Nova conversa":
        database.rename_conversation(
            conversation_id,
            user_id,
            title_from_message(message),
        )

    database.record_usage(
        user_id=user_id,
        conversation_id=conversation_id,
        event_type="chat",
        model=MODEL,
        duration_ms=duration_ms,
        success=True,
    )

    return jsonify({
        "reply": reply,
        "conversation_id": conversation_id,
        "duration_ms": duration_ms,
    })


# =========================================================
# CHAT STREAM
# =========================================================

@app.post("/api/chat/stream")
@login_required
def chat_stream():
    if chat_rate_limited():
        return jsonify({
            "error": "Você enviou muitas mensagens rapidamente. Aguarde um minuto."
        }), 429

    data = request.get_json(silent=True) or {}
    user_id = current_user_id()
    message = str(data.get("message") or "").strip()
    image_data = data.get("image")
    device = data.get("device") or {}

    if not message and not image_data:
        return jsonify({"error": "Mensagem vazia."}), 400

    # Limite diário de mensagens do plano (429 porque o chat já trata esse código).
    from core.billing import service as billing

    try:
        billing.enforce(user_id, "chat_messages")
    except billing.LimitReached as exc:
        return jsonify(exc.result.to_dict()), 429

    conversation, conversation_id = prepare_conversation(
        user_id,
        data.get("conversation_id"),
        data.get("project_id"),
    )


    reminder_result = handle_reminder_message(
        user_id, conversation_id, message
    )

    if reminder_result is not None:
        database.add_message(
            conversation_id, user_id, "user", message
        )
        database.add_message(
            conversation_id,
            user_id,
            "assistant",
            reminder_result["reply"],
        )
        return reminder_stream_response(
            conversation_id, reminder_result
        )

    pending_result = handle_pending_memory(user_id, message, conversation_id)

    if pending_result is not None:
        reply = pending_result["reply"]

        database.add_message(
            conversation_id, user_id, "user", message
        )
        database.add_message(
            conversation_id, user_id, "assistant", reply
        )

        def pending_memory_stream():
            yield json_line({
                "type": "start",
                "conversation_id": conversation_id,
            })

            yield json_line({
                "type": "delta",
                "text": reply,
            })

            if pending_result["memory"] is not None:
                yield json_line({
                    "type": "memory_saved",
                    "memory": serialize(pending_result["memory"]),
                })

            yield json_line({
                "type": "done",
                "conversation_id": conversation_id,
            })

        return Response(
            stream_with_context(pending_memory_stream()),
            content_type="application/x-ndjson; charset=utf-8",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )


    memory_text = explicit_memory_request(message)

    if memory_text:
        memory = database.add_memory(user_id, memory_text)
        database.add_message(conversation_id, user_id, "user", message)
        reply = "Pronto — salvei isso na minha memória permanente. 🧠"
        database.add_message(conversation_id, user_id, "assistant", reply)

        def memory_stream():
            yield json_line({
                "type": "start",
                "conversation_id": conversation_id,
            })
            yield json_line({"type": "delta", "text": reply})
            yield json_line({
                "type": "memory_saved",
                "memory": serialize(memory),
            })
            yield json_line({
                "type": "done",
                "conversation_id": conversation_id,
            })

        return Response(
            stream_with_context(memory_stream()),
            content_type="application/x-ndjson; charset=utf-8",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )

    history, memories_rows, project = chat_context(
        user_id,
        conversation_id,
        message,
    )



    memory_suggestion = None
    candidate = detect_memory_candidate(message)

    if candidate:
        existing_memories = database.list_memories(user_id)

        already_saved = any(
            str(memory["content"]).strip().casefold()
            == candidate.casefold()
            for memory in existing_memories
        )

        if not already_saved:
            memory_suggestion = (
                "\n\n🧠 Quer que eu guarde essa informação "
                "para nossas próximas conversas? "
                "Responda sim ou não."
            )
            set_pending_memory(candidate, conversation_id)


    def generate():
        full_text = ""
        model_used = MODEL
        first_token_ms = None
        duration_ms = None
        started = time.perf_counter()

        yield json_line({
            "type": "start",
            "conversation_id": conversation_id,
        })

        try:
            for event in stream_reply(
                user_message=message,
                history=history,
                memories=memories_rows,
                device=device,
                image_data=image_data,
                project=project,
            ):
                event_type = event.get("type")

                if event_type == "model":
                    model_used = event.get("model") or model_used
                    continue

                if event_type == "delta":
                    text = event.get("text") or ""
                    if not text:
                        continue

                    full_text += text
                    if first_token_ms is None:
                        first_token_ms = event.get("first_token_ms")

                    yield json_line({
                        "type": "delta",
                        "text": text,
                    })
                    continue

                if event_type == "complete":
                    model_used = event.get("model") or model_used
                    duration_ms = event.get("duration_ms")
                    first_token_ms = (
                        event.get("first_token_ms")
                        if event.get("first_token_ms") is not None
                        else first_token_ms
                    )

            if not full_text.strip():
                raise RuntimeError("A IA encerrou sem produzir texto.")

            if memory_suggestion:
                full_text += memory_suggestion
                yield json_line({
                    "type": "delta",
                    "text": memory_suggestion,
                })

            if duration_ms is None:
                duration_ms = int((time.perf_counter() - started) * 1000)

            database.add_message(
                conversation_id,
                user_id,
                "user",
                message or "[Imagem enviada]",
            )
            database.add_message(
                conversation_id,
                user_id,
                "assistant",
                full_text,
                model=model_used,
                latency_ms=duration_ms,
                first_token_ms=first_token_ms,
            )

            if conversation["title"] == "Nova conversa":
                database.rename_conversation(
                    conversation_id,
                    user_id,
                    title_from_message(message),
                )

            database.record_usage(
                user_id=user_id,
                conversation_id=conversation_id,
                event_type="chat_stream",
                model=model_used,
                duration_ms=duration_ms,
                first_token_ms=first_token_ms,
                success=True,
            )

            yield json_line({
                "type": "done",
                "conversation_id": conversation_id,
                "model": model_used,
                "duration_ms": duration_ms,
                "first_token_ms": first_token_ms,
            })

        except GeneratorExit:
            if full_text.strip():
                try:
                    database.add_message(
                        conversation_id,
                        user_id,
                        "user",
                        message or "[Imagem enviada]",
                    )
                    database.add_message(
                        conversation_id,
                        user_id,
                        "assistant",
                        full_text,
                        model=model_used,
                        first_token_ms=first_token_ms,
                    )
                except Exception:
                    app.logger.exception("Erro ao salvar resposta parcial")
            raise

        except Exception as exc:
            duration = int((time.perf_counter() - started) * 1000)

            database.record_usage(
                user_id=user_id,
                conversation_id=conversation_id,
                event_type="chat_stream",
                model=model_used,
                duration_ms=duration,
                first_token_ms=first_token_ms,
                success=False,
                error_type=type(exc).__name__,
            )

            app.logger.exception("Erro no stream da Nexus")

            yield json_line({
                "type": "error",
                "error": "A Nexus perdeu a conexão durante a resposta.",
                "details": str(exc)[:300],
            })

    return Response(
        stream_with_context(generate()),
        content_type="application/x-ndjson; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# =========================================================
# MÉTRICAS
# =========================================================

@app.get("/api/usage")
@login_required
def usage():
    return jsonify(serialize(
        database.get_usage_summary(current_user_id())
    ))


@app.get("/favicon.ico")
def favicon():
    return Response(status=204)

@app.errorhandler(ValueError)
def invalid_request(exc):
    return jsonify({
        "error": str(exc)
    }), 400

@app.errorhandler(413)
def too_large(_):
    return jsonify({
        "error": "Arquivo ou imagem grande demais."
    }), 413


@app.errorhandler(Exception)
def unexpected_error(exc):
    if isinstance(exc, HTTPException):
        return jsonify({
            "error": exc.description or exc.name
        }), exc.code

    app.logger.exception("Erro inesperado")
    return jsonify({
        "error": "Erro interno da Nexus."
    }), 500


if __name__ == "__main__":
    is_prod = os.getenv("NEXUS_ENV", "").strip().lower() == "production"
    debug = os.getenv("NEXUS_DEBUG") == "1" and not is_prod
    app.run(
        host="127.0.0.1" if debug else "0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=debug,
        threaded=True,
    )
