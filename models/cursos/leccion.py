"""Elemento del contenido de un módulo. Hay tres tipos:

- `leccion`: texto, video de YouTube y materiales; el estudiante la marca como completada.
- `cuestionario`: preguntas que se corrigen solas; se completa al aprobarlo.
- `examen_escrito`: el estudiante responde con un texto y, si el docente lo pide, archivos
  Word o PDF; se completa cuando el docente aprueba la entrega. Las instrucciones van en `contenido`.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class TipoLeccion(str, enum.Enum):
    LECCION = "leccion"
    CUESTIONARIO = "cuestionario"
    EXAMEN_ESCRITO = "examen_escrito"


class Leccion(Base):
    __tablename__ = "leccion"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    modulo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("modulo_curso.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[TipoLeccion] = mapped_column(
        Enum(TipoLeccion, name="tipo_leccion", values_callable=lambda valores: [v.value for v in valores]),
        default=TipoLeccion.LECCION,
        server_default=TipoLeccion.LECCION.value,
    )
    titulo: Mapped[str] = mapped_column(String(150))
    contenido: Mapped[str] = mapped_column(Text, default="")
    url_video: Mapped[str | None] = mapped_column(String(500))
    duracion_minutos: Mapped[int | None] = mapped_column(Integer)
    orden: Mapped[int] = mapped_column(Integer, default=0)
    # Solo para exámenes escritos: si la entrega debe llevar al menos un archivo.
    adjuntos_obligatorios: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc
    )

    modulo: Mapped["ModuloCurso"] = relationship(back_populates="lecciones")  # noqa: F821
    recursos: Mapped[list["RecursoLeccion"]] = relationship(  # noqa: F821
        back_populates="leccion",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RecursoLeccion.orden",
    )
    archivos: Mapped[list["ArchivoLeccion"]] = relationship(  # noqa: F821
        back_populates="leccion",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(ArchivoLeccion.orden, ArchivoLeccion.fecha_creacion)",
    )
    cuestionario: Mapped["Cuestionario | None"] = relationship(  # noqa: F821
        back_populates="leccion", cascade="all, delete-orphan", passive_deletes=True, uselist=False
    )

    @property
    def archivos_listos(self) -> list["ArchivoLeccion"]:  # noqa: F821
        """Archivos ya subidos y revisados (los pendientes de confirmar no se muestran)."""
        return [archivo for archivo in self.archivos if archivo.confirmado]

    @property
    def tiene_cuestionario(self) -> bool:
        return self.cuestionario is not None
