"""Utilidades de fecha: toda la aplicación trabaja en UTC con zona horaria."""

from datetime import datetime, timezone

UTC = timezone.utc


def ahora_utc() -> datetime:
    """Fecha y hora actual en UTC, con zona horaria."""
    return datetime.now(UTC)


def asegurar_utc(fecha: datetime) -> datetime:
    """Añade UTC a una fecha sin zona (por ejemplo, leída desde SQLite en pruebas)."""
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)
