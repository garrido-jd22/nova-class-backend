"""Contratos de la conversación de cada lección (comentarios, preguntas y respuestas)."""

import enum
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from models.autenticacion.usuario import RolUsuario
from models.comunidad.mensaje_leccion import TipoMensaje


def _limpiar_contenido(valor: str) -> str:
    valor = valor.strip()
    if len(valor) < 2:
        raise ValueError("Escribe al menos 2 caracteres.")
    return valor


Contenido = Annotated[str, Field(max_length=3000), AfterValidator(_limpiar_contenido)]


class TipoMensajeRaiz(str, enum.Enum):
    """Lo que se puede publicar directamente en la lección."""

    COMENTARIO = "comentario"
    PREGUNTA = "pregunta"


class SolicitudMensaje(BaseModel):
    tipo: TipoMensajeRaiz = TipoMensajeRaiz.COMENTARIO
    contenido: Contenido = Field(examples=["¿Cómo aplico esto con estudiantes de primaria?"])


class SolicitudRespuesta(BaseModel):
    contenido: Contenido = Field(examples=["Puedes empezar con pausas activas de dos minutos."])


class SolicitudEditarMensaje(BaseModel):
    contenido: Contenido


class SolicitudDestacar(BaseModel):
    destacada: bool = Field(description="`true` marca la respuesta como la correcta; `false` lo quita.")


class AutorMensaje(BaseModel):
    id: uuid.UUID
    nombre_completo: str
    rol: RolUsuario
    foto_url: str | None = None
    es_docente_del_curso: bool = Field(description="Propietario o co-docente del curso.")


class MensajeRespuesta(BaseModel):
    id: uuid.UUID
    tipo: TipoMensaje
    contenido: str
    autor: AutorMensaje
    creado_en: datetime
    editado_en: datetime | None = None
    destacada: bool = Field(default=False, description="Respuesta marcada como la correcta de una pregunta.")
    resuelta: bool = Field(default=False, description="Pregunta con una respuesta destacada.")
    puede_editar: bool = False
    puede_borrar: bool = False
    puede_destacar: bool = Field(default=False, description="Si quien consulta puede destacar esta respuesta.")
    respuestas: list["MensajeRespuesta"] = Field(default_factory=list)


class ConversacionLeccion(BaseModel):
    mensajes: list[MensajeRespuesta] = Field(description="Los más recientes primero, con sus respuestas en orden.")
    total: int
    puede_moderar: bool = Field(description="Docente del curso o administrador: puede borrar cualquier mensaje.")


class PreguntaPendiente(BaseModel):
    id: uuid.UUID
    curso_id: uuid.UUID
    curso_titulo: str
    leccion_id: uuid.UUID
    leccion_titulo: str
    autor: AutorMensaje
    contenido: str
    creado_en: datetime
    total_respuestas: int


class PreguntasPendientes(BaseModel):
    preguntas: list[PreguntaPendiente] = Field(description="Las más antiguas primero (máximo 50).")
    total: int
