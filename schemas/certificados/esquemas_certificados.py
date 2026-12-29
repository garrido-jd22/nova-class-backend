"""Contratos de los certificados."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class CertificadoRespuesta(BaseModel):
    """Datos del certificado. Es lo mismo que ve cualquiera que lo verifique con su código."""

    model_config = ConfigDict(from_attributes=True)

    codigo: str = Field(examples=["NC-7KQ2-M9XD"])
    curso_id: uuid.UUID | None
    nombre_estudiante: str
    titulo_curso: str
    docentes: str
    minutos_totales: int | None = Field(exclude=True)
    fecha_emision: datetime

    @computed_field(description="Intensidad del curso en horas, si las lecciones tienen duración.")
    @property
    def horas(self) -> int | None:
        if not self.minutos_totales:
            return None
        return max(1, round(self.minutos_totales / 60))
