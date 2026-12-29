"""Docente invitado a editar un curso ajeno. El propietario vive en `curso.propietario_id`."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class CoDocenteCurso(Base):
    __tablename__ = "co_docente_curso"

    curso_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"), primary_key=True)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    curso: Mapped["Curso"] = relationship(back_populates="co_docentes")  # noqa: F821
    usuario: Mapped["Usuario"] = relationship()  # noqa: F821
