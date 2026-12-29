"""Lección marcada como completada dentro de una inscripción.

Apunta a la inscripción y a la lección; ninguna de las dos guarda referencia de vuelta
hacia aquí (salvo la relación ORM de la inscripción), así que no hay ciclos.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class ProgresoLeccion(Base):
    __tablename__ = "progreso_leccion"

    inscripcion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("inscripcion.id", ondelete="CASCADE"), primary_key=True
    )
    leccion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("leccion.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    completada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    inscripcion: Mapped["Inscripcion"] = relationship(back_populates="progresos")  # noqa: F821
