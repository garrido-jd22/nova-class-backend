"""Aviso dentro de la plataforma para una persona (la campana de notificaciones).

`clave` evita avisos repetidos: por ejemplo, un solo aviso de "curso nuevo" por curso y
persona, o un recordatorio por semana. Es única junto con el usuario.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from database.database import Base
from utils.fechas import ahora_utc


class TipoNotificacion(str, enum.Enum):
    SOLICITUD_DOCENTE = "solicitud_docente"
    CURSO_NUEVO = "curso_nuevo"
    CURSO_ACTUALIZADO = "curso_actualizado"
    RECORDATORIO_CURSO = "recordatorio_curso"
    ENTREGA_REVISADA = "entrega_revisada"
    INSCRITOS_CURSO = "inscritos_curso"
    ESTUDIANTE_APROBO = "estudiante_aprobo"
    ESTUDIANTE_REPROBO = "estudiante_reprobo"
    ENTREGA_POR_REVISAR = "entrega_por_revisar"


class Notificacion(Base):
    __tablename__ = "notificacion"
    __table_args__ = (
        UniqueConstraint("usuario_id", "clave", name="uq_notificacion_usuario_clave"),
        Index("ix_notificacion_usuario_fecha", "usuario_id", "fecha_creacion"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"))
    tipo: Mapped[TipoNotificacion] = mapped_column(
        Enum(TipoNotificacion, name="tipo_notificacion", values_callable=lambda valores: [v.value for v in valores])
    )
    titulo: Mapped[str] = mapped_column(String(150))
    mensaje: Mapped[str] = mapped_column(String(300), default="")
    enlace: Mapped[str | None] = mapped_column(String(300))
    clave: Mapped[str | None] = mapped_column(String(200))
    leida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
