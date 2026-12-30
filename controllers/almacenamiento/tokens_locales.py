"""URLs firmadas del modo local: imitan a las de R2 para que el frontend no note la diferencia.

El token es un JWT corto con la clave del archivo, la operación permitida y su vencimiento.
"""

from datetime import timedelta

import jwt

from config import obtener_configuracion
from utils.fechas import ahora_utc

AUDIENCIA = "novaclass-archivos"


def crear(clave: str, operacion: str, segundos: int, **extra) -> str:
    configuracion = obtener_configuracion()
    datos = {"aud": AUDIENCIA, "clave": clave, "op": operacion, "exp": ahora_utc() + timedelta(seconds=segundos), **extra}
    return jwt.encode(datos, configuracion.jwt_secreto, algorithm=configuracion.jwt_algoritmo)


def leer(token: str, operacion: str) -> dict | None:
    """Datos del token si es válido, no venció y es para esa operación; si no, None."""
    configuracion = obtener_configuracion()
    try:
        datos = jwt.decode(token, configuracion.jwt_secreto, algorithms=[configuracion.jwt_algoritmo], audience=AUDIENCIA)
    except jwt.PyJWTError:
        return None
    if datos.get("op") != operacion or not isinstance(datos.get("clave"), str):
        return None
    return datos
