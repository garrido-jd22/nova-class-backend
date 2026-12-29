"""Solicitud de un estudiante para obtener el rol docente. La resuelve un administrador."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class EstadoSolicitud(str, enum.Enum):
    PENDIENTE = "pendiente"
    APROBADA = "aprobada"
    RECHAZADA = "rechazada"


class SolicitudDocente(Base):
    __tablename__ = "solicitud_docente"
    __table_args__ = (
        # Un usuario solo puede tener una solicitud pendiente a la vez.
        Index(
            "uq_solicitud_docente_pendiente_por_usuario",
            "usuario_id",
            unique=True,
            postgresql_where=text("estado = 'pendiente'"),
            sqlite_where=text("estado = 'pendiente'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    motivo: Mapped[str] = mapped_column(Text)
    estado: Mapped[EstadoSolicitud] = mapped_column(
        Enum(EstadoSolicitud, name="estado_solicitud", values_callable=lambda estados: [e.value for e in estados]),
        default=EstadoSolicitud.PENDIENTE,
        index=True,
    )
    respuesta: Mapped[str | None] = mapped_column(String(500))
    revisada_por_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    revisada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    # Relaciones solo en una dirección: Usuario no conoce sus solicitudes.
    usuario: Mapped["Usuario"] = relationship(foreign_keys=[usuario_id])  # noqa: F821
    revisada_por: Mapped["Usuario | None"] = relationship(foreign_keys=[revisada_por_id])  # noqa: F821
