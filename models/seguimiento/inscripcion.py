"""Inscripción de un usuario en un curso publicado."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class Inscripcion(Base):
    __tablename__ = "inscripcion"
    __table_args__ = (UniqueConstraint("curso_id", "usuario_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    curso_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    fecha_inscripcion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    ultima_actividad: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    curso: Mapped["Curso"] = relationship()  # noqa: F821
    usuario: Mapped["Usuario"] = relationship()  # noqa: F821
    progresos: Mapped[list["ProgresoLeccion"]] = relationship(  # noqa: F821
        back_populates="inscripcion", cascade="all, delete-orphan", passive_deletes=True
    )
    intentos: Mapped[list["IntentoCuestionario"]] = relationship(  # noqa: F821
        cascade="all, delete-orphan", passive_deletes=True
    )
