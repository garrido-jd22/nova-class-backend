"""Contratos del estado de salud del servicio."""

from typing import Literal

from pydantic import BaseModel, Field


class RespuestaSalud(BaseModel):
    """Estado del API y de su conexión a la base de datos."""

    estado: Literal["ok"] = Field(description="El servicio responde.")
    version: str = Field(description="Versión desplegada del API.", examples=["0.1.0"])
    entorno: str = Field(description="Entorno de ejecución.", examples=["local"])
    base_datos: Literal["ok"] = Field(description="La base de datos responde.")
