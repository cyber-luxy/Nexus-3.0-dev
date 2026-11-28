"""
NEXUS 3.0 - Recuperacao de senha.
Geracao e verificacao de tokens seguros.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

TOKEN_EXPIRATION_MINUTES = 15


def generate_reset_token():
    """Gera um token aleatorio para o link de recuperacao."""
    return secrets.token_urlsafe(32)


def hash_reset_token(token):
    """Calcula o hash do token para armazenamento seguro."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_expiration():
    """Retorna o horario em que o token expira."""
    return datetime.now(timezone.utc) + timedelta(
        minutes=TOKEN_EXPIRATION_MINUTES
    )


def token_is_expired(expires_at):
    """Verifica se um token ultrapassou a validade."""
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    return datetime.now(timezone.utc) >= expires_at
