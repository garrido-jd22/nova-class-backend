"""Direcciones públicas de los archivos subidos (disco local o bucket público de R2)."""

from controllers.perfiles.servicio_almacenamiento import PREFIJO_MEDIA, url_publica

__all__ = ["PREFIJO_MEDIA", "url_media"]


def url_media(ruta: str | None) -> str | None:
    """Convierte la clave guardada en la base (`perfiles/fotos/x.webp`) en una URL absoluta."""
    return url_publica(ruta)
