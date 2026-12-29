"""Apariencia de la plataforma (color principal). Una sola fila que edita el administrador."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from database.database import Base
from utils.fechas import ahora_utc

ID_CONFIGURACION = 1


class ColorMarca(str, enum.Enum):
    """Paletas disponibles para el color principal. El frontend define sus tonos claro y oscuro."""

    AZUL = "azul"
    INDIGO = "indigo"
    VIOLETA = "violeta"
    TURQUESA = "turquesa"
    ESMERALDA = "esmeralda"


class ConfiguracionPlataforma(Base):
    __tablename__ = "configuracion_plataforma"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=ID_CONFIGURACION)
    color: Mapped[ColorMarca] = mapped_column(
        Enum(ColorMarca, name="color_marca", values_callable=lambda colores: [c.value for c in colores]),
        default=ColorMarca.AZUL,
    )
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    actualizado_por_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="SET NULL"), nullable=True
    )
