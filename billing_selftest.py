"""
Autoteste do motor de planos e limites. Rode na pasta do projeto:

    py billing_selftest.py

Usa um usuário de teste temporário e apaga tudo que criou no final.
"""

import uuid

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

import database  # noqa: F401
from core.billing import service
from core.billing.plans import CREDIT_COST, PLANS

USER = "selftest-" + uuid.uuid4().hex[:12]
passed = 0


def check(label, condition):
    global passed
    if not condition:
        raise AssertionError(f"FALHOU: {label}")
    passed += 1
    print(f"[OK] {label}")


def denied(user, metric, amount=1):
    try:
        service.enforce(user, metric, amount)
    except service.LimitReached:
        return True
    return False


try:
    service.ensure_schema()
    service.delete_user_billing_data(USER)

    # --- Plano Grátis -------------------------------------------------
    check("usuário novo começa no Grátis", service.get_effective_plan(USER) == "free")

    chat_limit = PLANS["free"]["limits"]["chat_messages_per_day"]
    for _ in range(chat_limit):
        service.enforce(USER, "chat_messages")
    check(f"{chat_limit} mensagens liberadas no Grátis", True)
    check("a mensagem seguinte é bloqueada", denied(USER, "chat_messages"))

    credit_limit = PLANS["free"]["limits"]["creative_credits_per_month"]
    for _ in range(credit_limit):
        service.enforce(USER, "creative_credits", 1)
    check(f"{credit_limit} créditos liberados no Grátis", True)
    check("o crédito seguinte é bloqueado", denied(USER, "creative_credits", 1))

    # --- Recursos por plano -------------------------------------------
    try:
        service.require_feature(USER, "image_edit")
        check("edição de imagem bloqueada no Grátis", False)
    except service.FeatureLocked:
        check("edição de imagem bloqueada no Grátis", True)

    # --- Créditos extras e devolução ----------------------------------
    service.grant_credits(USER, 5, days=30, reason="selftest")
    r = service.enforce(USER, "creative_credits", 3)
    check("créditos extras são usados quando o plano acaba", len(r.grants) == 1 and r.from_plan == 0)
    acct = service.get_account(USER)
    check("sobram 2 créditos extras", acct["usage"]["creative_credits"]["bonus_remaining"] == 2)
    service.refund(r)
    service.refund(r)  # segunda devolução não pode duplicar
    acct = service.get_account(USER)
    check("devolução restaura 5 e não duplica", acct["usage"]["creative_credits"]["bonus_remaining"] == 5)
    check("pedido maior que o saldo é bloqueado inteiro", denied(USER, "creative_credits", 6))
    acct = service.get_account(USER)
    check("bloqueio não consome nada", acct["usage"]["creative_credits"]["bonus_remaining"] == 5)

    # --- Passe temporário ---------------------------------------------
    service.grant_pass(USER, "plus", days=1, reason="selftest")
    check("passe Plus vira o plano efetivo", service.get_effective_plan(USER) == "plus")
    service.enforce(USER, "chat_messages")
    check("limite do Plus libera mais mensagens", True)
    service.require_feature(USER, "image_edit")
    check("edição de imagem liberada no Plus", True)

    # --- Assinatura -----------------------------------------------------
    service.set_subscription(USER, "pro", billing_cycle="month", provider="selftest")
    check("assinatura Pro (sem vencimento) vale mais que o passe", service.get_effective_plan(USER) == "pro")
    check("vídeo liberado no Pro", service.has_feature(USER, "video"))
    service.set_subscription(
        USER, "pro", billing_cycle="month", status="canceled",
        period_end=service.now_utc() - service.GRACE - service.timedelta(hours=1),
        provider="selftest",
    )
    check("assinatura vencida volta ao plano do passe", service.get_effective_plan(USER) == "plus")

    # --- Resumo da conta -------------------------------------------------
    acct = service.get_account(USER)
    check("resumo traz plano, limites e uso", acct["plan"] == "plus" and "usage" in acct and "limits" in acct)
    check("custos de crédito disponíveis", acct["credit_cost"] == CREDIT_COST)

    print(f"\nTODOS OS {passed} TESTES PASSARAM.")
finally:
    service.delete_user_billing_data(USER)
    print("[LIMPEZA] dados do usuário de teste removidos.")
