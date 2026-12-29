"""Registro esperando que la persona confirme su correo con el código enviado.

La cuenta (`usuario`) solo se crea al validar el código, así no quedan cuentas con
correos que no existen. Guarda el hash de la contraseña y el HMAC del código, nunca el texto.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from database.database import Base
from utils.fechas import ahora_utc


class RegistroPendiente(Base):
    __tablename__ = "registro_pendiente"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    correo: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    nombres: Mapped[str] = mapped_column(String(120))
    apellidos: Mapped[str] = mapped_column(String(120))
    contrasena_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(String(20))
    codigo_hash: Mapped[str | None] = mapped_column(String(64))
    expira_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intentos: Mapped[int] = mapped_column(Integer, default=0)
    envios_en_ventana: Mapped[int] = mapped_column(Integer, default=0)
    inicio_ventana: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    ultimo_envio_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
