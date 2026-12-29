"""Contratos de las solicitudes para obtener el rol docente."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from models.usuarios.solicitud_docente import EstadoSolicitud
from schemas.usuarios.esquemas_usuarios import UsuarioResumen


class SolicitudCrearSolicitudDocente(BaseModel):
    motivo: str = Field(
        min_length=20,
        max_length=1000,
        description="Por qué quiere ser docente: formación, experiencia o el curso que planea crear.",
        examples=["Soy licenciada en educación especial y quiero compartir un curso sobre DUA en el aula."],
    )


class SolicitudResolverSolicitudDocente(BaseModel):
    respuesta: str | None = Field(default=None, max_length=500, description="Comentario opcional para el usuario.")


class SolicitudDocenteRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    motivo: str
    estado: EstadoSolicitud
    respuesta: str | None
    revisada_en: datetime | None
    fecha_creacion: datetime


class SolicitudDocenteAdminRespuesta(SolicitudDocenteRespuesta):
    """Vista del administrador: incluye quién la pidió."""

    usuario: UsuarioResumen


class RespuestaListaSolicitudes(BaseModel):
    elementos: list[SolicitudDocenteAdminRespuesta]
    total: int
    pagina: int
    tamano_pagina: int
