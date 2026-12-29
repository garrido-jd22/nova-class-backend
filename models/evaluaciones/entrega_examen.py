"""Entrega de un examen escrito y sus archivos adjuntos.

La entrega apunta a la lección (el examen) y a la inscripción del estudiante; cada archivo
apunta a su entrega. Si la entrega se rechaza, el estudiante puede enviar otra: se guardan todas
y la más reciente es la que cuenta. Los archivos se guardan fuera de la carpeta pública de media.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class EstadoEntrega(str, enum.Enum):
    PENDIENTE = "pendiente"
    APROBADA = "aprobada"
    RECHAZADA = "rechazada"


class EntregaExamen(Base):
    __tablename__ = "entrega_examen"
    __table_args__ = (Index("ix_entrega_examen_leccion_inscripcion", "leccion_id", "inscripcion_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    leccion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("leccion.id", ondelete="CASCADE"))
    inscripcion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("inscripcion.id", ondelete="CASCADE"), index=True)
    texto: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[EstadoEntrega] = mapped_column(
        Enum(EstadoEntrega, name="estado_entrega", values_callable=lambda valores: [v.value for v in valores]),
        default=EstadoEntrega.PENDIENTE,
        index=True,
    )
    comentario: Mapped[str] = mapped_column(Text, default="")
    revisado_por_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    fecha_entrega: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    fecha_revision: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    leccion: Mapped["Leccion"] = relationship()  # noqa: F821
    inscripcion: Mapped["Inscripcion"] = relationship()  # noqa: F821
    revisado_por: Mapped["Usuario | None"] = relationship()  # noqa: F821
    archivos: Mapped[list["ArchivoEntrega"]] = relationship(
        back_populates="entrega", cascade="all, delete-orphan", passive_deletes=True, order_by="ArchivoEntrega.orden"
    )


class ArchivoEntrega(Base):
    __tablename__ = "archivo_entrega"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entrega_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entrega_examen.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(255))
    ruta: Mapped[str] = mapped_column(String(255))
    tipo_mime: Mapped[str] = mapped_column(String(120))
    tamano_bytes: Mapped[int] = mapped_column(Integer)
    orden: Mapped[int] = mapped_column(Integer, default=0)

    entrega: Mapped[EntregaExamen] = relationship(back_populates="archivos")
