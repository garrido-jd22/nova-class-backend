"""Módulo (unidad o sección) de un curso."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class ModuloCurso(Base):
    __tablename__ = "modulo_curso"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    curso_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(150))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    orden: Mapped[int] = mapped_column(Integer, default=0)
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    curso: Mapped["Curso"] = relationship(back_populates="modulos")  # noqa: F821
    lecciones: Mapped[list["Leccion"]] = relationship(  # noqa: F821
        back_populates="modulo",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Leccion.orden",
    )
