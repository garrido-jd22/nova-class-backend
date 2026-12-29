"""Material de apoyo de una lección, enlazado por URL (lecturas, presentaciones, documentos)."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base


class RecursoLeccion(Base):
    __tablename__ = "recurso_leccion"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    leccion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("leccion.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(150))
    url: Mapped[str] = mapped_column(String(500))
    orden: Mapped[int] = mapped_column(Integer, default=0)

    leccion: Mapped["Leccion"] = relationship(back_populates="recursos")  # noqa: F821
