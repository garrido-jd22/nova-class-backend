"""Conversación de una lección: comentarios, preguntas y sus respuestas.

Un mensaje raíz es un comentario o una pregunta; las respuestas apuntan a su raíz con
`padre_id` (un solo nivel). La respuesta que el docente destaca lleva `destacada=True`,
así la pregunta no guarda referencia a sus hijas y no hay ciclos. `curso_id` se copia de
la lección para listar rápido las preguntas pendientes de un curso.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class TipoMensaje(str, enum.Enum):
    COMENTARIO = "comentario"
    PREGUNTA = "pregunta"
    RESPUESTA = "respuesta"


class MensajeLeccion(Base):
    __tablename__ = "mensaje_leccion"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    curso_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"), index=True)
    leccion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("leccion.id", ondelete="CASCADE"), index=True)
    autor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    padre_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mensaje_leccion.id", ondelete="CASCADE"), index=True
    )
    tipo: Mapped[TipoMensaje] = mapped_column(
        Enum(TipoMensaje, name="tipo_mensaje", values_callable=lambda e: [m.value for m in e])
    )
    contenido: Mapped[str] = mapped_column(Text)
    destacada: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, index=True)
    editado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    autor: Mapped["Usuario"] = relationship(lazy="joined")  # noqa: F821
    respuestas: Mapped[list["MensajeLeccion"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="MensajeLeccion.creado_en",
    )
