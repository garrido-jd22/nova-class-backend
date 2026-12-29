"""Apariencia de la plataforma."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from models.plataforma.configuracion_plataforma import ColorMarca


class ConfiguracionRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    color: ColorMarca = Field(description="Paleta del color principal.")
    actualizado_en: datetime | None = None


class SolicitudConfiguracion(BaseModel):
    color: ColorMarca = Field(examples=["azul"])
