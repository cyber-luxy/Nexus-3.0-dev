"""
Administração de planos (rode na pasta do projeto).

  py billing_admin.py show <user_id>
  py billing_admin.py set-plan <user_id> <free|plus|pro> [--days 30] [--cycle month|year]
  py billing_admin.py grant-credits <user_id> <quantidade> [--days 30]
  py billing_admin.py grant-pass <user_id> <plus|pro> [--days 7]

Para descobrir o seu user_id, com o site aberto e logado, no console do
navegador (F12):
  fetch('/api/billing/me').then(r => r.json()).then(d => console.log(d.user_id))
"""

import argparse
import json
from datetime import timedelta

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

import database  # noqa: F401  (inicializa a conexão com o banco)
from core.billing import service


def main():
    parser = argparse.ArgumentParser(description="Administração de planos da Nexus")
    sub = parser.add_subparsers(dest="command", required=True)

    show = sub.add_parser("show")
    show.add_argument("user_id")

    setp = sub.add_parser("set-plan")
    setp.add_argument("user_id")
    setp.add_argument("plan", choices=["free", "plus", "pro"])
    setp.add_argument("--days", type=int, default=None, help="sem --days = sem vencimento")
    setp.add_argument("--cycle", choices=["month", "year"], default=None)

    credits = sub.add_parser("grant-credits")
    credits.add_argument("user_id")
    credits.add_argument("amount", type=int)
    credits.add_argument("--days", type=int, default=30)

    passp = sub.add_parser("grant-pass")
    passp.add_argument("user_id")
    passp.add_argument("plan", choices=["plus", "pro"])
    passp.add_argument("--days", type=int, default=7)

    args = parser.parse_args()

    if args.command == "set-plan":
        end = service.now_utc() + timedelta(days=args.days) if args.days else None
        service.set_subscription(
            args.user_id, args.plan, billing_cycle=args.cycle, status="active",
            period_start=service.now_utc() if args.days else None,
            period_end=end, provider="manual",
        )
        print(f"Plano de {args.user_id} agora é '{args.plan}'"
              + (f" por {args.days} dias." if args.days else " (sem vencimento)."))
    elif args.command == "grant-credits":
        service.grant_credits(args.user_id, args.amount, days=args.days, reason="admin")
        print(f"{args.amount} créditos concedidos por {args.days} dias.")
    elif args.command == "grant-pass":
        service.grant_pass(args.user_id, args.plan, days=args.days, reason="admin")
        print(f"Passe '{args.plan}' concedido por {args.days} dias.")

    print(json.dumps(service.get_account(args.user_id), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
