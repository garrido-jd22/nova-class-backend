"""Contratos del estudiante: inscripciones, aula y progreso."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from models.cursos.curso import ModoRuta
from models.cursos.leccion import TipoLeccion
from models.evaluaciones.entrega_examen import EstadoEntrega
from schemas.cursos.esquemas_cursos import ArchivoLeccionRespuesta, CursoCatalogo, RecursoRespuesta


class ProgresoCurso(BaseModel):
    lecciones_completadas: int
    total_lecciones: int
    porcentaje: int = Field(ge=0, le=100)
    completado: bool


class InscripcionResumen(BaseModel):
    """Tarjeta en "Mi aprendizaje"."""

    curso: CursoCatalogo
    fecha_inscripcion: datetime
    ultima_actividad: datetime
    progreso: ProgresoCurso
    siguiente_leccion_id: uuid.UUID | None = Field(description="Primera lección sin completar, para continuar.")
    certificado_codigo: str | None = Field(default=None, description="Código del certificado, si ya lo obtuvo.")


class ArchivoEntregaRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nombre: str
    tipo_mime: str
    tamano_bytes: int


class EntregaEstudiante(BaseModel):
    """Última entrega del estudiante en un examen escrito."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    estado: EstadoEntrega
    texto: str
    comentario: str = Field(description="Comentario del docente al revisar.")
    fecha_entrega: datetime
    fecha_revision: datetime | None
    archivos: list[ArchivoEntregaRespuesta]


class LeccionAula(BaseModel):
    """Elemento del curso tal como lo ve el estudiante. Si está bloqueado solo se envía el título."""

    id: uuid.UUID
    tipo: TipoLeccion
    titulo: str
    duracion_minutos: int | None
    completada: bool
    bloqueada: bool
    tiene_cuestionario: bool = Field(
        default=False, description="La lección se completa al aprobar su cuestionario."
    )
    contenido: str = ""
    video_youtube_id: str | None = None
    recursos: list[RecursoRespuesta] = Field(default_factory=list)
    archivos: list[ArchivoLeccionRespuesta] = Field(
        default_factory=list, description="Materiales PDF y videos subidos; la URL para verlos se pide aparte."
    )
    adjuntos_obligatorios: bool = Field(default=False, description="Examen escrito: la entrega debe llevar archivos.")
    entrega: EntregaEstudiante | None = Field(default=None, description="Examen escrito: la última entrega.")


class ModuloAula(BaseModel):
    id: uuid.UUID
    titulo: str
    descripcion: str
    lecciones: list[LeccionAula]


class CursoAula(BaseModel):
    id: uuid.UUID
    titulo: str
    resumen: str
    portada_url: str | None = None
    modo_ruta: ModoRuta
    docente: str
    docente_id: uuid.UUID
    co_docentes: list[str]
    fecha_inscripcion: datetime
    progreso: ProgresoCurso
    siguiente_leccion_id: uuid.UUID | None
    certificado_codigo: str | None = None
    modulos: list[ModuloAula]
