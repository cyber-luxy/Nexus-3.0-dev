"""Rotas HTTP de planos e uso."""

from flask import jsonify

from . import service
from .plans import CREDIT_COST, public_plans


def init_billing(app, login_required, current_user_id):
    try:
        service.ensure_schema()
    except Exception as exc:  # o banco pode estar fora do ar na hora de subir
        app.logger.warning("[BILLING] Não foi possível preparar as tabelas agora: %s", exc)

    @app.errorhandler(service.LimitReached)
    def _limit_reached(exc):
        return jsonify(exc.result.to_dict()), 402

    @app.errorhandler(service.FeatureLocked)
    def _feature_locked(exc):
        return jsonify(exc.to_dict()), 402

    @app.get("/api/billing/plans")
    def billing_plans():
        return jsonify({"plans": public_plans(), "credit_cost": dict(CREDIT_COST)})

    @app.get("/api/billing/me")
    @login_required
    def billing_me():
        return jsonify(service.get_account(current_user_id()))
