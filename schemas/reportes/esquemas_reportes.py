"""Reporte de un curso para sus docentes, con alertas tempranas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ResumenCurso(BaseModel):
    inscritos: int
    activos_7_dias: int = Field(description="Con actividad en los últimos 7 días.")
    completaron: int
    certificados: int
    progreso_promedio: int = Field(description="Porcentaje promedio de avance de los inscritos.")
    preguntas_sin_responder: int
    entregas_por_revisar: int = Field(default=0, description="Entregas de exámenes escritos que esperan revisión.")


class AvanceLeccion(BaseModel):
    leccion_id: uuid.UUID
    titulo: str
    modulo: str
    completaron: int
    porcentaje: int = Field(description="Porcentaje de inscritos que la completaron.")
    mensajes: int = Field(description="Comentarios y preguntas en la lección.")


class EstadisticaPregunta(BaseModel):
    pregunta_id: uuid.UUID
    enunciado: str
    respuestas: int = Field(description="Intentos que respondieron la pregunta.")
    porcentaje_acierto: int
    dificil: bool = Field(description="La mayoría falla (con al menos 3 respuestas).")


class ReporteCuestionario(BaseModel):
    leccion_id: uuid.UUID
    leccion_titulo: str
    puntaje_aprobacion: int
    presentaron: int
    aprobaron: int
    promedio_mejor_puntaje: int | None = None
    preguntas: list[EstadisticaPregunta]


class EstudianteReporte(BaseModel):
    id: uuid.UUID
    nombre_completo: str
    foto_url: str | None = None
    porcentaje: int
    completado: bool
    certificado: bool
    fecha_inscripcion: datetime
    ultima_actividad: datetime
    dias_sin_actividad: int
    inactivo: bool = Field(description="Sin terminar y sin actividad hace 14 días o más.")


class ReporteCurso(BaseModel):
    curso_id: uuid.UUID
    titulo: str
    dias_para_inactividad: int
    resumen: ResumenCurso
    lecciones: list[AvanceLeccion]
    cuestionarios: list[ReporteCuestionario]
    estudiantes: list[EstudianteReporte] = Field(description="Primero los inactivos, luego por menor avance.")
