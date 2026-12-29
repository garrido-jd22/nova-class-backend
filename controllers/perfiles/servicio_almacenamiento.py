"""Guardado de archivos subidos. Hoy en disco local; cambiar a S3 solo toca este módulo.

Hay dos carpetas: la de media, que se sirve en público (fotos y portadas), y la privada,
que nunca se publica (entregas de exámenes) y solo se lee desde endpoints con permisos.
"""

import logging
import uuid
from pathlib import Path

from config import obtener_configuracion

logger = logging.getLogger("novaclass.almacenamiento")


def _crear(ruta: str) -> Path:
    directorio = Path(ruta).resolve()
    directorio.mkdir(parents=True, exist_ok=True)
    return directorio


def directorio_media() -> Path:
    return _crear(obtener_configuracion().directorio_media)


def directorio_privado() -> Path:
    return _crear(obtener_configuracion().directorio_privado)


def _base(privado: bool) -> Path:
    return directorio_privado() if privado else directorio_media()


def guardar(contenido: bytes, carpeta: str, extension: str, privado: bool = False) -> str:
    """Guarda el archivo con un nombre aleatorio y devuelve su ruta relativa (`carpeta/uuid.ext`)."""
    destino = _base(privado) / carpeta
    destino.mkdir(parents=True, exist_ok=True)
    nombre = f"{uuid.uuid4().hex}.{extension}"
    (destino / nombre).write_bytes(contenido)
    return f"{carpeta}/{nombre}"


def ruta_absoluta(ruta: str, privado: bool = False) -> Path | None:
    """Ruta en disco de un archivo guardado, o None si saldría de su carpeta."""
    base = _base(privado)
    archivo = (base / ruta).resolve()
    if base not in archivo.parents:
        logger.warning("Ruta fuera de la carpeta de archivos ruta=%s", ruta)
        return None
    return archivo


def eliminar(ruta: str | None, privado: bool = False) -> None:
    """Borra un archivo guardado antes. Nunca sale de su carpeta."""
    if not ruta:
        return
    archivo = ruta_absoluta(ruta, privado)
    if archivo is None:
        return
    try:
        archivo.unlink(missing_ok=True)
    except OSError:
        logger.exception("No se pudo borrar el archivo ruta=%s", ruta)
