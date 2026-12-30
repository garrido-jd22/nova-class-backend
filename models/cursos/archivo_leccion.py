"""Archivo subido a una lección: material en PDF o video. Vive en la zona privada del almacenamiento.

Se crea al pedir la URL de subida (`confirmado=False`) y se confirma cuando el archivo ya
está guardado y pasó la revisión de tipo. Solo los confirmados se muestran.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base
from utils.fechas import ahora_utc


class TipoArchivoLeccion(str, enum.Enum):
    MATERIAL = "material"
    VIDEO = "video"


class ArchivoLeccion(Base):
    __tablename__ = "archivo_leccion"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    leccion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("leccion.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[TipoArchivoLeccion] = mapped_column(
        Enum(TipoArchivoLeccion, name="tipo_archivo_leccion", values_callable=lambda e: [m.value for m in e])
    )
    titulo: Mapped[str] = mapped_column(String(150))
    nombre_original: Mapped[str] = mapped_column(String(200))
    clave: Mapped[str] = mapped_column(String(300), unique=True)
    tipo_mime: Mapped[str] = mapped_column(String(100))
    tamano_bytes: Mapped[int] = mapped_column(BigInteger)
    orden: Mapped[int] = mapped_column(Integer, default=0)
    confirmado: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    leccion: Mapped["Leccion"] = relationship(back_populates="archivos")  # noqa: F821
