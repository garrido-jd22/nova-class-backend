"""Renderizado de las plantillas HTML de correo con Jinja2 (escape automático)."""

from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

DIRECTORIO_PLANTILLAS = Path(__file__).resolve().parents[2] / "utils" / "static" / "correos"


@lru_cache
def _entorno() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(DIRECTORIO_PLANTILLAS)),
        autoescape=select_autoescape(["html", "xml"]),
    )


def renderizar_plantilla(nombre_plantilla: str, **contexto) -> str:
    """Renderiza una plantilla de `utils/static/correos`."""
    return _entorno().get_template(nombre_plantilla).render(**contexto)
