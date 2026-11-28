"""
Motor de planos e limites da Nexus.

Uso nas rotas (a cobrança de uso roda SEMPRE no servidor):

    from core.billing import service as billing

    billing.enforce(user_id, "chat_messages")            # 1 mensagem
    r = billing.enforce(user_id, "creative_credits", 1)  # 1 imagem
    try:
        ...gera a imagem...
    except Exception:
        billing.refund(r)                                # devolve se falhou
        raise

    billing.require_feature(user_id, "image_edit")       # recurso por plano

Os erros LimitReached e FeatureLocked herdam de ValueError, então os
"except ValueError" que já existem nas rotas mostram a mensagem sem quebrar.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import database

from .plans import (
    CREDIT_COST,
    FEATURE_LABELS,
    METRICS,
    PLAN_ORDER,
    PLANS,
    get_plan,
    plan_rank,
)

# Brasil não tem horário de verão desde 2019: UTC-3 fixo evita depender de tzdata.
BR_TZ = timezone(timedelta(hours=-3))

# Tolerância para webhook atrasado antes de rebaixar a conta para o Grátis.
GRACE = timedelta(days=2)

_SCHEMA_READY = False

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS subscriptions (
        user_id TEXT PRIMARY KEY,
        plan TEXT NOT NULL DEFAULT 'free',
        billing_cycle TEXT,
        status TEXT NOT NULL DEFAULT 'active',
        current_period_start TIMESTAMPTZ,
        current_period_end TIMESTAMPTZ,
        provider TEXT,
        provider_customer_id TEXT,
        provider_subscription_id TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS usage_counters (
        user_id TEXT NOT NULL,
        metric TEXT NOT NULL,
        period_key TEXT NOT NULL,
        used INTEGER NOT NULL DEFAULT 0,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (user_id, metric, period_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS credit_grants (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        amount INTEGER NOT NULL,
        remaining INTEGER NOT NULL,
        reason TEXT,
        expires_at TIMESTAMPTZ NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_credit_grants_user ON credit_grants (user_id, expires_at)",
    """
    CREATE TABLE IF NOT EXISTS plan_passes (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        plan TEXT NOT NULL,
        reason TEXT,
        expires_at TIMESTAMPTZ NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_plan_passes_user ON plan_passes (user_id, expires_at)",
]

STOCK_QUERIES = {
    "reminders_pending": (
        "SELECT COUNT(*) AS n FROM reminders "
        "WHERE user_id = %s AND status = 'pending'"
    ),
    "memories": "SELECT COUNT(*) AS n FROM memories WHERE user_id = %s",
}


# =========================================================
# Erros e resultado
# =========================================================

@dataclass
class ConsumeResult:
    allowed: bool
    metric: str
    amount: int
    plan: str
    limit: int
    used: int = 0
    message: str = ""
    uid: str = ""
    period_key: str = ""
    from_plan: int = 0
    grants: list = field(default_factory=list)
    refunded: bool = False

    def to_dict(self):
        return {
            "code": "limit_reached",
            "error": self.message,
            "metric": self.metric,
            "plan": self.plan,
            "limit": self.limit,
            "used": self.used,
            "upgrade": True,
        }


class LimitReached(ValueError):
    def __init__(self, result):
        self.result = result
        super().__init__(result.message)


class FeatureLocked(ValueError):
    def __init__(self, feature, plan_code):
        self.feature = feature
        self.plan = plan_code
        label = FEATURE_LABELS.get(feature, "Este recurso")
        name = get_plan(plan_code)["name"]
        super().__init__(
            f"{label} não está disponível no plano {name}. Faça upgrade para usar."
        )

    def to_dict(self):
        return {
            "code": "feature_locked",
            "error": str(self),
            "feature": self.feature,
            "plan": self.plan,
            "upgrade": True,
        }


# =========================================================
# Utilitários
# =========================================================

def _conn():
    return database.pool.connection()


def _get(row, key, idx=0):
    if isinstance(row, dict):
        return row[key]
    return row[idx]


def _as_dt(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00").replace(" ", "T", 1))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _uid(user_id):
    return str(user_id)


def now_utc():
    return datetime.now(timezone.utc)


def br_now():
    return now_utc().astimezone(BR_TZ)


def _period_key(period):
    n = br_now()
    return n.strftime("%Y-%m-%d") if period == "day" else n.strftime("%Y-%m")


def _next_reset(period):
    n = br_now()
    if period == "day":
        nxt = (n + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        year, month = (n.year + 1, 1) if n.month == 12 else (n.year, n.month + 1)
        nxt = n.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)
    return nxt.astimezone(timezone.utc).isoformat()


def _limit_message(metric, plan_code, limit):
    name = get_plan(plan_code)["name"]
    if metric == "chat_messages":
        return (
            f"Você atingiu o limite de {limit} mensagens por dia do plano {name}. "
            "O contador reinicia à meia-noite (horário de Brasília) ou você pode fazer upgrade."
        )
    if metric == "creative_credits":
        return (
            f"Seus créditos criativos deste mês acabaram (plano {name}: {limit} por mês). "
            "Eles renovam no início do próximo mês, ou você pode fazer upgrade ou comprar créditos extras."
        )
    if metric == "reminders_pending":
        return (
            f"Você atingiu o limite de {limit} lembretes pendentes do plano {name}. "
            "Cancele algum ou faça upgrade para criar mais."
        )
    if metric == "memories":
        return (
            f"Você atingiu o limite de {limit} memórias do plano {name}. "
            "Apague algumas na aba Memórias ou faça upgrade para guardar mais."
        )
    return f"Limite do plano {name} atingido."


# =========================================================
# Banco
# =========================================================

def ensure_schema():
    global _SCHEMA_READY
    with _conn() as conn:
        for statement in SCHEMA:
            conn.execute(statement)
        conn.commit()
    _SCHEMA_READY = True


def _ready():
    if not _SCHEMA_READY:
        ensure_schema()


# =========================================================
# Plano efetivo
# =========================================================

def _subscription_plan(plan, status, end, now):
    if plan not in PLANS:
        return "free"
    if status == "active" and end is None:
        return plan  # concedido manualmente, sem vencimento
    if status in ("active", "canceled", "past_due") and end and now < end + GRACE:
        return plan  # "canceled" mantém o acesso até o fim do período pago
    return "free"


def _resolve_plan(conn, uid, now):
    meta = {
        "subscription_plan": "free",
        "billing_cycle": None,
        "status": None,
        "current_period_end": None,
        "pass": None,
    }
    base = "free"

    sub = conn.execute(
        "SELECT plan, billing_cycle, status, current_period_end "
        "FROM subscriptions WHERE user_id = %s",
        (uid,),
    ).fetchone()

    if sub:
        plan = _get(sub, "plan", 0)
        cycle = _get(sub, "billing_cycle", 1)
        status = _get(sub, "status", 2)
        end = _as_dt(_get(sub, "current_period_end", 3))
        base = _subscription_plan(plan, status, end, now)
        meta.update(
            subscription_plan=base,
            billing_cycle=cycle,
            status=status,
            current_period_end=end.isoformat() if end else None,
        )

    passes = conn.execute(
        "SELECT plan, expires_at FROM plan_passes "
        "WHERE user_id = %s AND expires_at > %s",
        (uid, now),
    ).fetchall()

    best = None
    for row in passes:
        code = _get(row, "plan", 0)
        if code in PLANS and (best is None or plan_rank(code) > plan_rank(best[0])):
            best = (code, _as_dt(_get(row, "expires_at", 1)))

    effective = base
    if best and plan_rank(best[0]) > plan_rank(base):
        effective = best[0]
        meta["pass"] = {"plan": best[0], "expires_at": best[1].isoformat()}

    return effective, meta


def get_effective_plan(user_id):
    _ready()
    with _conn() as conn:
        plan_code, _ = _resolve_plan(conn, _uid(user_id), now_utc())
    return plan_code


# =========================================================
# Consumo (limites por período)
# =========================================================

_UPSERT_USAGE = """
    INSERT INTO usage_counters (user_id, metric, period_key, used, updated_at)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (user_id, metric, period_key)
    DO UPDATE SET
        used = usage_counters.used + EXCLUDED.used,
        updated_at = EXCLUDED.updated_at
    WHERE usage_counters.used + EXCLUDED.used <= %s
    RETURNING used
"""


def _take_from_grants(conn, uid, need, now):
    grants = conn.execute(
        "SELECT id, remaining FROM credit_grants "
        "WHERE user_id = %s AND remaining > 0 AND expires_at > %s "
        "ORDER BY expires_at ASC",
        (uid, now),
    ).fetchall()

    taken = []
    for row in grants:
        if need <= 0:
            break
        grant_id = _get(row, "id", 0)
        take = min(need, int(_get(row, "remaining", 1)))
        updated = conn.execute(
            "UPDATE credit_grants SET remaining = remaining - %s "
            "WHERE id = %s AND remaining >= %s RETURNING remaining",
            (take, grant_id, take),
        ).fetchone()
        if updated:
            taken.append((grant_id, take))
            need -= take
    return need, taken


def consume(user_id, metric, amount=1):
    """Gasta 'amount' do limite. Nunca estoura, mesmo com várias abas ao mesmo tempo."""
    _ready()
    cfg = METRICS.get(metric)
    if not cfg or cfg["kind"] != "period":
        raise ValueError(f"Métrica desconhecida: {metric}")
    amount = int(amount)
    if amount < 1:
        raise ValueError("A quantidade precisa ser pelo menos 1.")

    uid = _uid(user_id)
    now = now_utc()
    key = _period_key(cfg["period"])

    with _conn() as conn:
        plan_code, _ = _resolve_plan(conn, uid, now)
        limit = int(get_plan(plan_code)["limits"][cfg["limit_key"]])

        row = conn.execute(
            "SELECT used FROM usage_counters "
            "WHERE user_id = %s AND metric = %s AND period_key = %s",
            (uid, metric, key),
        ).fetchone()
        used = int(_get(row, "used", 0)) if row else 0

        take_plan = max(0, min(amount, limit - used))
        if take_plan:
            updated = conn.execute(
                _UPSERT_USAGE, (uid, metric, key, take_plan, now, limit)
            ).fetchone()
            if updated:
                used = int(_get(updated, "used", 0))
            else:
                take_plan = 0  # outra requisição gastou antes

        need = amount - take_plan
        grants_used = []
        if need and cfg["grants"]:
            need, grants_used = _take_from_grants(conn, uid, need, now)

        if need:
            conn.rollback()
            return ConsumeResult(
                allowed=False, metric=metric, amount=amount, plan=plan_code,
                limit=limit, used=used, uid=uid, period_key=key,
                message=_limit_message(metric, plan_code, limit),
            )

        conn.commit()

    return ConsumeResult(
        allowed=True, metric=metric, amount=amount, plan=plan_code, limit=limit,
        used=used, uid=uid, period_key=key, from_plan=take_plan, grants=grants_used,
    )


def enforce(user_id, metric, amount=1):
    result = consume(user_id, metric, amount)
    if not result.allowed:
        raise LimitReached(result)
    return result


def refund(result):
    """Devolve o que foi gasto (use quando a geração falhar depois de cobrar)."""
    if not result or not result.allowed or result.refunded:
        return
    now = now_utc()
    with _conn() as conn:
        if result.from_plan:
            n = result.from_plan
            conn.execute(
                "UPDATE usage_counters "
                "SET used = CASE WHEN used - %s < 0 THEN 0 ELSE used - %s END, "
                "updated_at = %s "
                "WHERE user_id = %s AND metric = %s AND period_key = %s",
                (n, n, now, result.uid, result.metric, result.period_key),
            )
        for grant_id, n in result.grants:
            conn.execute(
                "UPDATE credit_grants SET remaining = remaining + %s WHERE id = %s",
                (n, grant_id),
            )
        conn.commit()
    result.refunded = True


# =========================================================
# Limites por quantidade (stock) e recursos por plano
# =========================================================

def enforce_stock(user_id, metric, adding=1):
    """Bloqueia quando a quantidade atual + adding passaria do limite do plano."""
    _ready()
    cfg = METRICS.get(metric)
    if not cfg or cfg["kind"] != "stock" or metric not in STOCK_QUERIES:
        raise ValueError(f"Métrica desconhecida: {metric}")

    with _conn() as conn:
        plan_code, _ = _resolve_plan(conn, _uid(user_id), now_utc())
        limit = int(get_plan(plan_code)["limits"][cfg["limit_key"]])
        row = conn.execute(STOCK_QUERIES[metric], (user_id,)).fetchone()
        current = int(_get(row, "n", 0))

    if current + adding > limit:
        raise LimitReached(ConsumeResult(
            allowed=False, metric=metric, amount=adding, plan=plan_code,
            limit=limit, used=current,
            message=_limit_message(metric, plan_code, limit),
        ))
    return current


def has_feature(user_id, feature):
    plan_code = get_effective_plan(user_id)
    return bool(get_plan(plan_code)["features"].get(feature))


def require_feature(user_id, feature):
    plan_code = get_effective_plan(user_id)
    if not get_plan(plan_code)["features"].get(feature):
        raise FeatureLocked(feature, plan_code)


# =========================================================
# Resumo da conta (tela "Plano e uso")
# =========================================================

def get_account(user_id):
    _ready()
    uid = _uid(user_id)
    now = now_utc()

    with _conn() as conn:
        plan_code, meta = _resolve_plan(conn, uid, now)
        plan = get_plan(plan_code)
        limits = plan["limits"]

        def used_in(metric, period):
            row = conn.execute(
                "SELECT used FROM usage_counters "
                "WHERE user_id = %s AND metric = %s AND period_key = %s",
                (uid, metric, _period_key(period)),
            ).fetchone()
            return int(_get(row, "used", 0)) if row else 0

        chat_used = used_in("chat_messages", "day")
        credits_used = used_in("creative_credits", "month")

        bonus_row = conn.execute(
            "SELECT COALESCE(SUM(remaining), 0) AS total FROM credit_grants "
            "WHERE user_id = %s AND remaining > 0 AND expires_at > %s",
            (uid, now),
        ).fetchone()
        bonus = int(_get(bonus_row, "total", 0))

        def count_stock(metric):
            try:
                row = conn.execute(STOCK_QUERIES[metric], (user_id,)).fetchone()
                return int(_get(row, "n", 0))
            except Exception:
                conn.rollback()
                return None

        reminders = count_stock("reminders_pending")
        memories = count_stock("memories")

    return {
        "user_id": uid,
        "plan": plan_code,
        "plan_name": plan["name"],
        "billing_cycle": meta["billing_cycle"],
        "status": meta["status"],
        "current_period_end": meta["current_period_end"],
        "pass": meta["pass"],
        "limits": dict(limits),
        "features": dict(plan["features"]),
        "usage": {
            "chat_messages": {
                "used": chat_used,
                "limit": limits["chat_messages_per_day"],
                "period": "day",
                "resets_at": _next_reset("day"),
            },
            "creative_credits": {
                "used": credits_used,
                "limit": limits["creative_credits_per_month"],
                "bonus_remaining": bonus,
                "period": "month",
                "resets_at": _next_reset("month"),
            },
            "reminders_pending": {
                "used": reminders,
                "limit": limits["reminders_pending_max"],
            },
            "memories": {
                "used": memories,
                "limit": limits["memories_max"],
            },
        },
        "credit_cost": dict(CREDIT_COST),
    }


# =========================================================
# Administração (usado por billing_admin.py e, depois, pelos webhooks)
# =========================================================

def set_subscription(
    user_id, plan, billing_cycle=None, status="active",
    period_start=None, period_end=None, provider=None,
    provider_customer_id=None, provider_subscription_id=None,
):
    _ready()
    if plan not in PLANS:
        raise ValueError(f"Plano inválido: {plan}")
    now = now_utc()
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO subscriptions (
                user_id, plan, billing_cycle, status,
                current_period_start, current_period_end,
                provider, provider_customer_id, provider_subscription_id,
                updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                plan = EXCLUDED.plan,
                billing_cycle = EXCLUDED.billing_cycle,
                status = EXCLUDED.status,
                current_period_start = EXCLUDED.current_period_start,
                current_period_end = EXCLUDED.current_period_end,
                provider = EXCLUDED.provider,
                provider_customer_id = EXCLUDED.provider_customer_id,
                provider_subscription_id = EXCLUDED.provider_subscription_id,
                updated_at = EXCLUDED.updated_at
            """,
            (
                _uid(user_id), plan, billing_cycle, status, period_start, period_end,
                provider, provider_customer_id, provider_subscription_id, now,
            ),
        )
        conn.commit()


def grant_credits(user_id, amount, days=30, reason="bonus"):
    _ready()
    amount = int(amount)
    if amount < 1:
        raise ValueError("A quantidade precisa ser pelo menos 1.")
    grant_id = str(uuid.uuid4())
    with _conn() as conn:
        conn.execute(
            "INSERT INTO credit_grants (id, user_id, amount, remaining, reason, expires_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (grant_id, _uid(user_id), amount, amount, reason, now_utc() + timedelta(days=int(days))),
        )
        conn.commit()
    return grant_id


def grant_pass(user_id, plan, days=7, reason="passe"):
    _ready()
    if plan not in PLAN_ORDER:
        raise ValueError(f"Plano inválido: {plan}")
    pass_id = str(uuid.uuid4())
    with _conn() as conn:
        conn.execute(
            "INSERT INTO plan_passes (id, user_id, plan, reason, expires_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (pass_id, _uid(user_id), plan, reason, now_utc() + timedelta(days=int(days))),
        )
        conn.commit()
    return pass_id


def delete_user_billing_data(user_id):
    """Apaga tudo de planos/uso do usuário (útil ao excluir a conta ou em testes)."""
    _ready()
    uid = _uid(user_id)
    with _conn() as conn:
        for table in ("usage_counters", "credit_grants", "plan_passes", "subscriptions"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        conn.commit()
