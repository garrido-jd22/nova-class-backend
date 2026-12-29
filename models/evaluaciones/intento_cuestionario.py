"""Intento de un estudiante sobre un cuestionario y las opciones que marcó.

El intento apunta al cuestionario y a la inscripción; cada respuesta apunta al intento y a
la opción elegida. Las relaciones solo van hacia arriba, así que no hay ciclos. Si el estudiante
se retira del curso, sus intentos se borran con la inscripción.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class IntentoCuestionario(Base):
    __tablename__ = "intento_cuestionario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    cuestionario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cuestionario.id", ondelete="CASCADE"), index=True
    )
    inscripcion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("inscripcion.id", ondelete="CASCADE"), index=True
    )
    puntaje: Mapped[int] = mapped_column(Integer)
    aciertos: Mapped[int] = mapped_column(Integer)
    total_preguntas: Mapped[int] = mapped_column(Integer)
    aprobado: Mapped[bool] = mapped_column(Boolean)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    respuestas: Mapped[list["RespuestaIntento"]] = relationship(
        back_populates="intento", cascade="all, delete-orphan", passive_deletes=True
    )


class RespuestaIntento(Base):
    __tablename__ = "respuesta_intento"

    intento_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intento_cuestionario.id", ondelete="CASCADE"), primary_key=True
    )
    opcion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opcion_pregunta.id", ondelete="CASCADE"), primary_key=True, index=True
    )

    intento: Mapped[IntentoCuestionario] = relationship(back_populates="respuestas")
