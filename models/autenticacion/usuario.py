"""Cuenta de usuario con su rol global en la plataforma."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc
from utils.media import url_media


class RolUsuario(str, enum.Enum):
    """Roles globales. El rol dentro de un curso (propietario, co-docente) se modela aparte."""

    ADMINISTRADOR = "administrador"
    DOCENTE = "docente"
    ESTUDIANTE = "estudiante"
    PADRE = "padre"


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    correo: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    nombres: Mapped[str] = mapped_column(String(120))
    apellidos: Mapped[str] = mapped_column(String(120), default="")
    contrasena_hash: Mapped[str] = mapped_column(String(255))
    # Identificador estable de la cuenta de Google ("sub"), si la persona entró con Google.
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    rol: Mapped[RolUsuario] = mapped_column(
        Enum(RolUsuario, name="rol_usuario", values_callable=lambda roles: [rol.value for rol in roles]),
        default=RolUsuario.ESTUDIANTE,
        index=True,
    )
    activo: Mapped[bool] = mapped_column(default=True)
    ultimo_acceso: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Protección del inicio de sesión: tras varios intentos fallidos se exige un código por correo.
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    bloqueado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Perfil
    titular: Mapped[str] = mapped_column(String(150), default="", server_default="")
    descripcion: Mapped[str] = mapped_column(Text, default="", server_default="")
    anios_experiencia: Mapped[int | None] = mapped_column(Integer)
    foto_ruta: Mapped[str | None] = mapped_column(String(300))
    portada_ruta: Mapped[str | None] = mapped_column(String(300))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc
    )

    sesiones: Mapped[list["SesionUsuario"]] = relationship(  # noqa: F821
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )

    formacion: Mapped[list["FormacionUsuario"]] = relationship(  # noqa: F821
        cascade="all, delete-orphan", passive_deletes=True, order_by="FormacionUsuario.orden"
    )
    certificaciones: Mapped[list["CertificacionUsuario"]] = relationship(  # noqa: F821
        cascade="all, delete-orphan", passive_deletes=True, order_by="CertificacionUsuario.orden"
    )
    experiencia: Mapped[list["ExperienciaUsuario"]] = relationship(  # noqa: F821
        cascade="all, delete-orphan", passive_deletes=True, order_by="ExperienciaUsuario.orden"
    )
    redes: Mapped[list["RedSocialUsuario"]] = relationship(  # noqa: F821
        cascade="all, delete-orphan", passive_deletes=True, order_by="RedSocialUsuario.red"
    )

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}".strip()

    @property
    def foto_url(self) -> str | None:
        return url_media(self.foto_ruta)

    @property
    def portada_url(self) -> str | None:
        return url_media(self.portada_ruta)
