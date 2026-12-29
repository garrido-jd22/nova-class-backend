"""Código de un solo uso enviado por correo para desbloquear el inicio de sesión.

Solo se guarda el HMAC del código. El `id` es el identificador público del desafío
que el frontend envía al verificar o reenviar.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class DesafioOtp(Base):
    __tablename__ = "desafio_otp"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("usuario.id", ondelete="CASCADE"), unique=True, index=True
    )
    codigo_hash: Mapped[str | None] = mapped_column(String(64))
    expira_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intentos: Mapped[int] = mapped_column(Integer, default=0)
    envios_en_ventana: Mapped[int] = mapped_column(Integer, default=0)
    inicio_ventana: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    ultimo_envio_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    usuario: Mapped["Usuario"] = relationship()  # noqa: F821
