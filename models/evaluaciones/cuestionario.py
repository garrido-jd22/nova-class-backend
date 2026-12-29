"""Cuestionario de una lección: sirve para autoevaluaciones cortas y para exámenes.

Un examen es simplemente una lección cuyo único contenido es su cuestionario. Cada lección
tiene como máximo un cuestionario y, si lo tiene, el estudiante la completa al aprobarlo.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class TipoPregunta(str, enum.Enum):
    OPCION_UNICA = "opcion_unica"
    OPCION_MULTIPLE = "opcion_multiple"
    VERDADERO_FALSO = "verdadero_falso"


class Cuestionario(Base):
    __tablename__ = "cuestionario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    leccion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("leccion.id", ondelete="CASCADE"), unique=True, index=True
    )
    instrucciones: Mapped[str] = mapped_column(Text, default="")
    puntaje_aprobacion: Mapped[int] = mapped_column(Integer, default=70)
    intentos_maximos: Mapped[int | None] = mapped_column(Integer)
    mostrar_respuestas: Mapped[bool] = mapped_column(Boolean, default=True)
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc
    )

    leccion: Mapped["Leccion"] = relationship(back_populates="cuestionario")  # noqa: F821
    preguntas: Mapped[list["PreguntaCuestionario"]] = relationship(
        back_populates="cuestionario",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PreguntaCuestionario.orden",
    )
    intentos: Mapped[list["IntentoCuestionario"]] = relationship(  # noqa: F821
        cascade="all, delete-orphan", passive_deletes=True
    )


class PreguntaCuestionario(Base):
    __tablename__ = "pregunta_cuestionario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    cuestionario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cuestionario.id", ondelete="CASCADE"), index=True
    )
    enunciado: Mapped[str] = mapped_column(Text)
    tipo: Mapped[TipoPregunta] = mapped_column(
        Enum(TipoPregunta, name="tipo_pregunta", values_callable=lambda e: [m.value for m in e])
    )
    explicacion: Mapped[str] = mapped_column(Text, default="")
    orden: Mapped[int] = mapped_column(Integer, default=0)

    cuestionario: Mapped[Cuestionario] = relationship(back_populates="preguntas")
    opciones: Mapped[list["OpcionPregunta"]] = relationship(
        back_populates="pregunta",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="OpcionPregunta.orden",
    )


class OpcionPregunta(Base):
    __tablename__ = "opcion_pregunta"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    pregunta_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pregunta_cuestionario.id", ondelete="CASCADE"), index=True
    )
    texto: Mapped[str] = mapped_column(String(500))
    es_correcta: Mapped[bool] = mapped_column(Boolean, default=False)
    orden: Mapped[int] = mapped_column(Integer, default=0)

    pregunta: Mapped[PreguntaCuestionario] = relationship(back_populates="opciones")
