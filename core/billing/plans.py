"""
Planos, preços e limites da Nexus.

TUDO que você quiser ajustar (preço, limite, recurso) fica aqui, neste arquivo.
Preços em centavos de real (R$ 19,90 = 1990).
Depois de editar, reinicie o servidor Flask.
"""

PLAN_ORDER = ["free", "plus", "pro"]

PLANS = {
    "free": {
        "name": "Grátis",
        "tagline": "Para conhecer a Nexus",
        "price_month_cents": 0,
        "price_year_cents": 0,
        "limits": {
            "chat_messages_per_day": 30,
            "creative_credits_per_month": 10,
            "reminders_pending_max": 10,
            "memories_max": 50,
        },
        "features": {"image_edit": False, "video": False},
    },
    "guest": {
        "name": "Visitante",
        "tagline": "Acesso temporário sem cadastro",
        "price_month_cents": 0,
        "price_year_cents": 0,
        "limits": {
            "chat_messages_per_day": 15,
            "creative_credits_per_month": 0,
            "reminders_pending_max": 3,
            "memories_max": 10,
        },
        "features": {"image_edit": False, "video": False},
    },
    "plus": {
        "name": "Plus",
        "tagline": "Para usar no dia a dia",
        "price_month_cents": 1990,
        "price_year_cents": 19900,
        "limits": {
            "chat_messages_per_day": 500,
            "creative_credits_per_month": 300,
            "reminders_pending_max": 300,
            "memories_max": 1500,
        },
        "features": {"image_edit": True, "video": False},
    },
    "pro": {
        "name": "Pro",
        "tagline": "Para quem cria e produz muito",
        "price_month_cents": 3990,
        "price_year_cents": 39900,
        "limits": {
            "chat_messages_per_day": 3000,
            "creative_credits_per_month": 1200,
            "reminders_pending_max": 1500,
            "memories_max": 10000,
        },
        "features": {"image_edit": True, "video": True},
    },
}

# Quanto cada ação criativa consome dos "créditos criativos" do mês.
CREDIT_COST = {
    "image": 1,
    "image_edit": 2,
    "video": 100,
}

# Como cada limite é medido.
#   period = quanto gasta e reinicia (dia ou mês)
#   stock  = quantidade que existe agora (ex.: lembretes pendentes)
METRICS = {
    "chat_messages": {
        "kind": "period",
        "period": "day",
        "grants": False,
        "limit_key": "chat_messages_per_day",
    },
    "creative_credits": {
        "kind": "period",
        "period": "month",
        "grants": True,
        "limit_key": "creative_credits_per_month",
    },
    "reminders_pending": {
        "kind": "stock",
        "limit_key": "reminders_pending_max",
    },
    "memories": {
        "kind": "stock",
        "limit_key": "memories_max",
    },
}

FEATURE_LABELS = {
    "image_edit": "A edição de imagens",
    "video": "A geração de vídeos",
}


def get_plan(code):
    return PLANS.get(code) or PLANS["free"]


def plan_rank(code):
    try:
        return PLAN_ORDER.index(code)
    except ValueError:
        return 0


def credit_cost(kind):
    return int(CREDIT_COST[kind])


def public_plans():
    """Versão dos planos segura para mostrar no site."""
    result = []
    for code in PLAN_ORDER:
        plan = PLANS[code]
        month = plan["price_month_cents"]
        year = plan["price_year_cents"]
        result.append({
            "code": code,
            "name": plan["name"],
            "tagline": plan["tagline"],
            "price_month_cents": month,
            "price_year_cents": year,
            "year_months_free": round(12 - year / month) if month and year else 0,
            "limits": dict(plan["limits"]),
            "features": dict(plan["features"]),
        })
    return result
