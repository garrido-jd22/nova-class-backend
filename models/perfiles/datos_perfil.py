"""Trayectoria del usuario que se muestra en su perfil: formación, certificaciones,
experiencia docente y redes sociales.

Cada tabla apunta al usuario (hacia arriba); `usuario` no guarda referencias a ellas.
"""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from database.database import Base


class RedSocial(str, enum.Enum):
    LINKEDIN = "linkedin"
    X = "x"
    FACEBOOK = "facebook"
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"
    SITIO_WEB = "sitio_web"


def _usuario_id() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)


class FormacionUsuario(Base):
    """Título académico (licenciatura, maestría, doctorado…)."""

    __tablename__ = "formacion_usuario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = _usuario_id()
    titulo: Mapped[str] = mapped_column(String(150))
    institucion: Mapped[str] = mapped_column(String(150))
    anio: Mapped[int | None] = mapped_column(Integer)
    orden: Mapped[int] = mapped_column(Integer, default=0)


class CertificacionUsuario(Base):
    __tablename__ = "certificacion_usuario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = _usuario_id()
    nombre: Mapped[str] = mapped_column(String(150))
    entidad: Mapped[str] = mapped_column(String(150))
    anio: Mapped[int | None] = mapped_column(Integer)
    url: Mapped[str | None] = mapped_column(String(500))
    orden: Mapped[int] = mapped_column(Integer, default=0)


class ExperienciaUsuario(Base):
    """Experiencia como docente. Sin `anio_fin` significa que sigue en el cargo."""

    __tablename__ = "experiencia_usuario"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = _usuario_id()
    cargo: Mapped[str] = mapped_column(String(150))
    institucion: Mapped[str] = mapped_column(String(150))
    anio_inicio: Mapped[int] = mapped_column(Integer)
    anio_fin: Mapped[int | None] = mapped_column(Integer)
    descripcion: Mapped[str] = mapped_column(Text, default="")
    orden: Mapped[int] = mapped_column(Integer, default=0)


class RedSocialUsuario(Base):
    __tablename__ = "red_social_usuario"
    __table_args__ = (UniqueConstraint("usuario_id", "red"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = _usuario_id()
    red: Mapped[RedSocial] = mapped_column(
        Enum(RedSocial, name="red_social", values_callable=lambda valores: [v.value for v in valores])
    )
    url: Mapped[str] = mapped_column(String(500))
