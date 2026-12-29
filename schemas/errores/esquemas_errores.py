"""Contrato único de error que devuelve toda la API."""

from typing import Any

from pydantic import BaseModel, Field


class RespuestaError(BaseModel):
    """Cuerpo de cualquier error controlado de la API."""

    codigo: str = Field(description="Código estable y legible por el frontend.", examples=["RECURSO_NO_ENCONTRADO"])
    mensaje: str = Field(description="Mensaje seguro en español para mostrar al usuario.", examples=["El curso no existe."])
    detalles: Any | None = Field(default=None, description="Información adicional no sensible, por ejemplo campos inválidos.")
