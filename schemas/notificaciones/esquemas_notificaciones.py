"""Contratos de las notificaciones de la campana."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from models.notificaciones.notificacion import TipoNotificacion


class NotificacionRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: TipoNotificacion
    titulo: str
    mensaje: str
    enlace: str | None = Field(description="Ruta del frontend a la que lleva el aviso.")
    leida_en: datetime | None
    fecha_creacion: datetime


class ListaNotificaciones(BaseModel):
    no_leidas: int
    elementos: list[NotificacionRespuesta]
