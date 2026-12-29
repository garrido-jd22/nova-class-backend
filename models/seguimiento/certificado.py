"""Certificado de un curso aprobado.

Guarda una copia de los nombres al momento de emitirlo: si después cambia el curso o el
nombre del estudiante, el certificado sigue diciendo lo mismo. Si el curso se borra, el
certificado se conserva (curso_id queda en NULL) y sigue siendo verificable.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from database.database import Base
from utils.fechas import ahora_utc


class Certificado(Base):
    __tablename__ = "certificado"
    __table_args__ = (UniqueConstraint("usuario_id", "curso_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    curso_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("curso.id", ondelete="SET NULL"), index=True)
    nombre_estudiante: Mapped[str] = mapped_column(String(250))
    titulo_curso: Mapped[str] = mapped_column(String(150))
    docentes: Mapped[str] = mapped_column(String(500))
    minutos_totales: Mapped[int | None] = mapped_column(Integer)
    fecha_emision: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
