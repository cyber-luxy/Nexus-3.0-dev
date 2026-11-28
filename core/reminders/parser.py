from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re
import unicodedata


DEFAULT_TIMEZONE = "America/Sao_Paulo"

MONTHS = {
    "janeiro": 1, "fevereiro": 2, "marco": 3,
    "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9,
    "outubro": 10, "novembro": 11, "dezembro": 12,
}


def _normalize(text):
    text = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _extract_content(text):
    value = str(text or "").strip()

    value = re.sub(r"^\s*nexus[\s,:-]*", "", value, count=1, flags=re.IGNORECASE)
    value = re.sub(
        r"^\s*(?:por favor\s+)?(?:me\s+)?"
        r"(?:lembre|lembra|lembrar|avise|avisa)\b"
        r"(?:\s+(?:de|que|para|pra))?\s*",
        "", value, count=1, flags=re.IGNORECASE
    )
    value = re.sub(
        r"^\s*(?:(?:crie|criar|cria|marque|marcar|marca|"
        r"agende|agendar|agenda|adicione|adicionar|"
        r"coloque|colocar|faz|faca|faça)\s+)?"
        r"(?:um\s+)?lembrete(?:\s+(?:pra|para)\s+mim)?\s*[:,-]?\s*",
        "", value, count=1, flags=re.IGNORECASE
    )
    value = re.sub(
        r"^\s*(?:quero|preciso)\s+(?:que\s+)?"
        r"(?:voce|você|vc)\s+(?:me\s+)?"
        r"(?:lembre|lembra|avise|avisa)\b\s*(?:de|que)?\s*",
        "", value, count=1, flags=re.IGNORECASE
    )

    value = re.sub(
        r"\bdaqui\s+a?\s*\d+\s+(?:minutos?|mins?|horas?|dias?|semanas?)\b",
        " ", value, count=1, flags=re.IGNORECASE
    )
    value = re.sub(r"\bamanh[ãa]\b|\bhoje\b", " ", value, count=1, flags=re.IGNORECASE)
    value = re.sub(
        r"\bdia\s+\d{1,2}(?:\s+de\s+[a-záàâãéêíóôõúç]+)?",
        " ", value, count=1, flags=re.IGNORECASE
    )
    value = re.sub(
        r"\b(?:às\s*\d{1,2}(?:[:h]\d{2}|h\b)?|as\s*\d{1,2}(?:[:h]\d{2}|h\b))",
        " ", value, count=1, flags=re.IGNORECASE
    )
    value = re.sub(r"^\s*(?:por favor|pra mim|para mim)\s*[:, -]*", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" ,.:;-\t")


def parse_time_response(message, due_date, now=None, timezone_name=DEFAULT_TIMEZONE):
    """
    Interpreta uma resposta isolada de horário e combina com uma data existente.
    Exemplos: 15h, às 15:30, 8 da manhã, 3 da tarde.
    """
    text = _normalize(message).strip()
    tz = ZoneInfo(timezone_name)

    now = now or datetime.now(tz)
    now = now.replace(tzinfo=tz) if now.tzinfo is None else now.astimezone(tz)

    if not due_date:
        return {
            "status": "invalid",
            "message": "Não encontrei a data do lembrete."
        }

    if isinstance(due_date, datetime):
        target_date = due_date.date()
    else:
        target_date = due_date

    if not hasattr(target_date, "year"):
        return {
            "status": "invalid",
            "message": "A data do lembrete é inválida."
        }

    match = re.fullmatch(
        r"(?:as?\s*)?(\d{1,2})(?::(\d{2}))?\s*(h)?"
        r"(?:\s*(da\s+manha|da\s+tarde|da\s+noite|manha|tarde|noite))?",
        text
    )

    if not match:
        return {
            "status": "invalid",
            "message": "Não reconheci esse horário. Exemplos: 15h ou 15:30."
        }

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    period = match.group(4) or ""

    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return {
            "status": "invalid",
            "message": "O horário informado é inválido."
        }

    if period:
        if hour < 1 or hour > 12:
            return {
                "status": "invalid",
                "message": "Use um horário válido para manhã, tarde ou noite."
            }

        if "tarde" in period or "noite" in period:
            if hour < 12:
                hour += 12
        elif "manha" in period and hour == 12:
            hour = 0

    due = datetime(
        target_date.year,
        target_date.month,
        target_date.day,
        hour,
        minute,
        tzinfo=tz,
    )

    if due <= now:
        return {
            "status": "invalid",
            "message": "Esse horário já passou. Escolha um horário futuro."
        }

    return {
        "status": "ready",
        "due_at": due,
        "timezone": timezone_name,
    }


def parse_reminder(message, now=None, timezone_name=DEFAULT_TIMEZONE):
    original = str(message or "").strip()
    text = _normalize(original)

    if not re.search(
        r"\b(?:lembre|lembra|lembrar|avise|avisa|"
        r"nao esquecer|lembrete|marcar|marca|agendar|agenda|nao posso esquecer)\b",
        text
    ):
        return None

    content = _extract_content(original)
    if len(content) < 2:
        return {
            "status": "needs_content",
            "message": "O que você quer que eu lembre?"
        }

    tz = ZoneInfo(timezone_name)
    now = now or datetime.now(tz)
    now = now.replace(tzinfo=tz) if now.tzinfo is None else now.astimezone(tz)

    due = None
    date_found = False
    time_found = False
    relative_exact_time = False

    relative = re.search(
        r"\bdaqui\s+a?\s*(\d+)\s+(minutos?|mins?|horas?|dias?|semanas?)\b",
        text
    )

    if relative:
        amount = int(relative.group(1))
        unit = relative.group(2)

        if amount <= 0 or amount > 3650:
            return {"status": "invalid", "message": "O prazo informado precisa ser válido."}

        if unit.startswith(("minuto", "min")):
            due = now + timedelta(minutes=amount)
            relative_exact_time = True
        elif unit.startswith("hora"):
            due = now + timedelta(hours=amount)
            relative_exact_time = True
        elif unit.startswith("dia"):
            due = now + timedelta(days=amount)
        else:
            due = now + timedelta(weeks=amount)

        date_found = True

    elif re.search(r"\bamanha\b", text):
        due = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        date_found = True

    elif re.search(r"\bhoje\b", text):
        due = now.replace(hour=0, minute=0, second=0, microsecond=0)
        date_found = True

    else:
        match = re.search(r"\bdia\s+(\d{1,2})(?:\s+de\s+([a-z]+))?", text)

        if match:
            day = int(match.group(1))
            month_name = match.group(2)

            if not 1 <= day <= 31:
                return {"status": "invalid", "message": "O dia informado não é válido."}

            if month_name:
                month = MONTHS.get(month_name)
                if not month:
                    return {"status": "invalid", "message": "Não reconheci o mês informado."}
                year = now.year
                try:
                    due = now.replace(year=year, month=month, day=day, hour=0, minute=0, second=0, microsecond=0)
                except ValueError:
                    return {"status": "invalid", "message": "Essa data não existe."}
                if due <= now:
                    try:
                        due = due.replace(year=year + 1)
                    except ValueError:
                        return {"status": "invalid", "message": "Essa data não existe."}
            else:
                try:
                    due = now.replace(day=day, hour=0, minute=0, second=0, microsecond=0)
                except ValueError:
                    due = None

                if due is None or due <= now:
                    month = now.month + 1
                    year = now.year
                    if month > 12:
                        month = 1
                        year += 1
                    try:
                        due = now.replace(year=year, month=month, day=day, hour=0, minute=0, second=0, microsecond=0)
                    except ValueError:
                        return {"status": "invalid", "message": "Essa data não existe."}

            date_found = True

    if not date_found:
        return {"status": "needs_date", "message": "Qual dia você quer escolher?"}

    time_match = re.search(
        r"\bas\s*(\d{1,2})(?::(\d{2}))?\s*h?(?:(\d{2}))?\b",
        text
    )

    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2) or time_match.group(3) or 0)

        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            return {"status": "invalid", "message": "O horário informado não é válido."}

        due = due.replace(hour=hour, minute=minute, second=0, microsecond=0)
        time_found = True
    elif relative_exact_time:
        time_found = True

    if not time_found:
        return {
            "status": "needs_time",
            "content": content[:500],
            "due_at": due,
            "timezone": timezone_name,
            "message": "Que horário devo colocar nesse lembrete?"
        }

    if due <= now:
        return {"status": "invalid", "message": "Esse horário já passou. Escolha um horário futuro."}

    content = _extract_content(original)

    if len(content) < 2:
        return {"status": "needs_content", "message": "O que você quer que eu lembre?"}

    return {
        "status": "ready",
        "content": content[:500],
        "due_at": due,
        "timezone": timezone_name
    }
