"""Direcciones públicas de los archivos subidos."""

from config import obtener_configuracion

PREFIJO_MEDIA = "/media"


def url_media(ruta: str | None) -> str | None:
    """Convierte la ruta guardada en la base (`perfiles/fotos/x.webp`) en una URL absoluta."""
    if not ruta:
        return None
    return f"{obtener_configuracion().url_backend_limpia}{PREFIJO_MEDIA}/{ruta}"
