"""Verificación del estado del servicio y de la base de datos."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from config import obtener_configuracion


def consultar_salud(sesion: Session) -> dict:
    """Ejecuta una consulta mínima y devuelve el estado del servicio.

    Si PostgreSQL no responde, SQLAlchemy lanza `OperationalError` y el manejador
    global lo convierte en una respuesta 503 `BASE_DATOS_NO_DISPONIBLE`.
    """
    sesion.execute(text("SELECT 1"))
    configuracion = obtener_configuracion()
    return {
        "estado": "ok",
        "version": configuracion.version_aplicacion,
        "entorno": configuracion.entorno,
        "base_datos": "ok",
    }
