"""Único punto de entrada para guardar, leer y borrar archivos subidos.

Según `ALMACENAMIENTO` los archivos van a disco (`local`, para desarrollo) o a Cloudflare R2
(`r2`, producción). El resto de la aplicación solo guarda la *clave* (`carpeta/uuid.ext`) y
pide URLs a este módulo, así que cambiar de uno a otro no toca nada más.

Hay dos zonas:
- pública: fotos y portadas. En local se sirve en `/media`; en R2 sale del bucket público.
- privada: materiales, videos y entregas. Nunca tiene URL fija; solo URLs firmadas que vencen,
  emitidas después de revisar permisos.
"""

import logging
import uuid
from pathlib import Path
from urllib.parse import quote

from config import obtener_configuracion
from controllers.almacenamiento import r2, tokens_locales

logger = logging.getLogger("novaclass.almacenamiento")

PREFIJO_MEDIA = "/media"
RUTA_ARCHIVOS_LOCALES = "/v1/archivos/local"


def usa_r2() -> bool:
    return obtener_configuracion().usa_r2


# --------------------------
# Disco (modo local)
# --------------------------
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


def ruta_absoluta(ruta: str, privado: bool = False) -> Path | None:
    """Ruta en disco de un archivo guardado (solo modo local), o None si saldría de su carpeta."""
    base = _base(privado)
    archivo = (base / ruta).resolve()
    if base not in archivo.parents:
        logger.warning("Ruta fuera de la carpeta de archivos ruta=%s", ruta)
        return None
    return archivo


# --------------------------
# Operaciones
# --------------------------
def nueva_clave(carpeta: str, extension: str) -> str:
    return f"{carpeta.strip('/')}/{uuid.uuid4().hex}.{extension}"


def guardar(
    contenido: bytes, carpeta: str, extension: str, privado: bool = False, tipo_mime: str | None = None
) -> str:
    """Guarda el archivo con un nombre aleatorio y devuelve su clave (`carpeta/uuid.ext`)."""
    clave = nueva_clave(carpeta, extension)
    if usa_r2():
        r2.subir(clave, contenido, tipo_mime, privado)
        return clave
    destino = ruta_absoluta(clave, privado)
    if destino is None:
        raise ValueError("Carpeta de archivo no válida.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return clave


def eliminar(ruta: str | None, privado: bool = False) -> None:
    """Borra un archivo guardado antes. Nunca falla: un archivo huérfano no debe romper la petición."""
    if not ruta:
        return
    try:
        if usa_r2():
            r2.eliminar(ruta, privado)
            return
        archivo = ruta_absoluta(ruta, privado)
        if archivo is not None:
            archivo.unlink(missing_ok=True)
    except Exception:
        logger.exception("No se pudo borrar el archivo ruta=%s", ruta)


def tamano(ruta: str, privado: bool = True) -> int | None:
    """Tamaño en bytes, o None si el archivo no existe (sirve para confirmar una subida directa)."""
    if usa_r2():
        return r2.tamano(ruta, privado)
    archivo = ruta_absoluta(ruta, privado)
    if archivo is None or not archivo.is_file():
        return None
    return archivo.stat().st_size


def leer_inicio(ruta: str, privado: bool = True, cantidad: int = 64) -> bytes:
    """Primeros bytes del archivo, para revisar su firma (que un .pdf sea de verdad un PDF)."""
    if usa_r2():
        return r2.leer_inicio(ruta, privado, cantidad)
    archivo = ruta_absoluta(ruta, privado)
    if archivo is None or not archivo.is_file():
        return b""
    with archivo.open("rb") as lector:
        return lector.read(cantidad)


# --------------------------
# URLs
# --------------------------
def url_publica(ruta: str | None) -> str | None:
    """URL fija de un archivo público (foto o portada)."""
    if not ruta:
        return None
    if usa_r2():
        return r2.url_publica(ruta)
    return f"{obtener_configuracion().url_backend_limpia}{PREFIJO_MEDIA}/{ruta}"


def _disposicion(nombre: str, adjunto: bool) -> str:
    tipo = "attachment" if adjunto else "inline"
    ascii_seguro = nombre.encode("ascii", "ignore").decode().replace('"', "") or "archivo"
    return f"{tipo}; filename=\"{ascii_seguro}\"; filename*=UTF-8''{quote(nombre)}"


def url_lectura_firmada(ruta: str, nombre: str, tipo_mime: str | None, adjunto: bool = False) -> str:
    """URL temporal de un archivo privado. `inline` lo muestra en la página (PDF, video)."""
    segundos = obtener_configuracion().minutos_url_firmada * 60
    disposicion = _disposicion(nombre, adjunto)
    if usa_r2():
        return r2.url_lectura(ruta, segundos, tipo_mime, disposicion)
    token = tokens_locales.crear(ruta, "leer", segundos, mime=tipo_mime, disp=disposicion)
    return f"{obtener_configuracion().url_backend_limpia}{RUTA_ARCHIVOS_LOCALES}/{token}"


def url_subida_firmada(ruta: str, tipo_mime: str, tamano_maximo: int) -> str:
    """URL temporal para subir un archivo privado con PUT, directo desde el navegador."""
    segundos = obtener_configuracion().minutos_url_subida * 60
    if usa_r2():
        return r2.url_subida(ruta, segundos, tipo_mime)
    token = tokens_locales.crear(ruta, "subir", segundos, mime=tipo_mime, max=tamano_maximo)
    return f"{obtener_configuracion().url_backend_limpia}{RUTA_ARCHIVOS_LOCALES}/{token}"
