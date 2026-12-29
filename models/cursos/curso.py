"""Curso creado por un docente. Es la raíz del contenido: módulos → lecciones → recursos."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.media import url_media
from utils.fechas import ahora_utc


class AudienciaCurso(str, enum.Enum):
    """Quién puede ver el curso en el catálogo."""

    DOCENTES = "docentes"
    ESTUDIANTES = "estudiantes"
    TODOS = "todos"


class EstadoCurso(str, enum.Enum):
    BORRADOR = "borrador"
    PUBLICADO = "publicado"


class ModoRuta(str, enum.Enum):
    """Cómo avanza el estudiante por las lecciones."""

    LIBRE = "libre"
    SECUENCIAL = "secuencial"


class Curso(Base):
    __tablename__ = "curso"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    propietario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"), index=True)
    titulo: Mapped[str] = mapped_column(String(150))
    resumen: Mapped[str] = mapped_column(String(300), default="")
    descripcion: Mapped[str] = mapped_column(Text, default="")
    audiencia: Mapped[AudienciaCurso] = mapped_column(
        Enum(AudienciaCurso, name="audiencia_curso", values_callable=lambda valores: [v.value for v in valores]),
        default=AudienciaCurso.TODOS,
        index=True,
    )
    estado: Mapped[EstadoCurso] = mapped_column(
        Enum(EstadoCurso, name="estado_curso", values_callable=lambda valores: [v.value for v in valores]),
        default=EstadoCurso.BORRADOR,
        index=True,
    )
    modo_ruta: Mapped[ModoRuta] = mapped_column(
        Enum(ModoRuta, name="modo_ruta", values_callable=lambda valores: [v.value for v in valores]),
        default=ModoRuta.LIBRE,
        server_default=ModoRuta.LIBRE.value,
    )
    portada_ruta: Mapped[str | None] = mapped_column(String(255))
    publicado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc
    )

    propietario: Mapped["Usuario"] = relationship()  # noqa: F821
    co_docentes: Mapped[list["CoDocenteCurso"]] = relationship(  # noqa: F821
        back_populates="curso", cascade="all, delete-orphan", passive_deletes=True
    )
    modulos: Mapped[list["ModuloCurso"]] = relationship(  # noqa: F821
        back_populates="curso",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ModuloCurso.orden",
    )

    @property
    def portada_url(self) -> str | None:
        """Imagen de portada subida por el docente; sin ella el frontend muestra las iniciales."""
        return url_media(self.portada_ruta)
