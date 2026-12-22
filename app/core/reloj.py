"""Fecha y hora de Ecuador continental (UTC-5, sin horario de verano)."""
from datetime import date, datetime, timedelta, timezone

ECUADOR = timezone(timedelta(hours=-5))


def ahora() -> datetime:
    return datetime.now(ECUADOR).replace(tzinfo=None)


def hoy() -> date:
    return ahora().date()
