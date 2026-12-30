"""Contratos del constructor de cursos (vista del docente) y del catálogo."""

import enum
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field, field_validator

from models.cursos.curso import AudienciaCurso, EstadoCurso, ModoRuta
from models.cursos.archivo_leccion import TipoArchivoLeccion
from models.cursos.leccion import TipoLeccion
from schemas.usuarios.esquemas_usuarios import CorreoNormalizado, UsuarioResumen
from utils.youtube import extraer_id_youtube


def validar_url_youtube(valor: str | None) -> str | None:
    if valor is None or not valor.strip():
        return None
    if extraer_id_youtube(valor) is None:
        raise ValueError("Por ahora solo se admiten enlaces de YouTube (youtube.com o youtu.be).")
    return valor.strip()


def validar_url_recurso(valor: str) -> str:
    valor = valor.strip()
    if not valor.lower().startswith(("http://", "https://")):
        raise ValueError("El enlace debe empezar por http:// o https://.")
    return valor


def limpiar_texto(valor: str) -> str:
    return valor.strip()


UrlYoutube = Annotated[str | None, Field(default=None, max_length=500), AfterValidator(validar_url_youtube)]
UrlRecurso = Annotated[str, Field(max_length=500), AfterValidator(validar_url_recurso)]
Titulo = Annotated[str, Field(min_length=3, max_length=150), AfterValidator(limpiar_texto)]


class RolEnCurso(str, enum.Enum):
    PROPIETARIO = "propietario"
    CO_DOCENTE = "co_docente"
    ADMINISTRADOR = "administrador"


# --------------------------
# Entradas
# --------------------------
class SolicitudCrearCurso(BaseModel):
    titulo: Titulo = Field(examples=["Diseño Universal para el Aprendizaje en el aula"])
    resumen: str = Field(default="", max_length=300, description="Una o dos frases para el catálogo.")
    descripcion: str = Field(default="", max_length=10000)
    audiencia: AudienciaCurso = Field(default=AudienciaCurso.TODOS, description="Quién verá el curso en el catálogo.")
    modo_ruta: ModoRuta = Field(
        default=ModoRuta.LIBRE,
        description="libre: cualquier lección en cualquier orden. secuencial: cada lección se abre al completar la anterior.",
    )


class SolicitudActualizarCurso(BaseModel):
    titulo: Titulo | None = None
    resumen: str | None = Field(default=None, max_length=300)
    descripcion: str | None = Field(default=None, max_length=10000)
    audiencia: AudienciaCurso | None = None
    modo_ruta: ModoRuta | None = None


class SolicitudAgregarCoDocente(BaseModel):
    correo: CorreoNormalizado = Field(examples=["codocente@correo.com"])


class SolicitudModulo(BaseModel):
    titulo: Titulo = Field(examples=["Módulo 1. Fundamentos de neuroeducación"])
    descripcion: str = Field(default="", max_length=2000)


class SolicitudActualizarModulo(BaseModel):
    titulo: Titulo | None = None
    descripcion: str | None = Field(default=None, max_length=2000)


class RecursoEntrada(BaseModel):
    titulo: Annotated[str, Field(min_length=1, max_length=150), AfterValidator(limpiar_texto)]
    url: UrlRecurso


class SolicitudLeccion(BaseModel):
    tipo: TipoLeccion = Field(
        default=TipoLeccion.LECCION,
        description="`leccion` (texto, video y materiales), `cuestionario` o `examen_escrito`. No cambia después.",
    )
    titulo: Titulo = Field(examples=["¿Qué es la neuroplasticidad?"])
    contenido: str = Field(
        default="",
        max_length=50000,
        description="Texto de la lección o instrucciones del examen escrito (admite saltos de línea).",
    )
    url_video: UrlYoutube = Field(examples=["https://www.youtube.com/watch?v=dQw4w9WgXcQ"])
    duracion_minutos: int | None = Field(default=None, ge=1, le=600)
    recursos: list[RecursoEntrada] = Field(default_factory=list, max_length=20)
    adjuntos_obligatorios: bool = Field(
        default=False, description="Examen escrito: la entrega debe llevar al menos un archivo Word o PDF."
    )


class SolicitudActualizarLeccion(BaseModel):
    """Solo se aplican los campos enviados. `recursos` reemplaza la lista completa."""

    titulo: Titulo | None = None
    contenido: str | None = Field(default=None, max_length=50000)
    url_video: UrlYoutube = None
    duracion_minutos: int | None = Field(default=None, ge=1, le=600)
    recursos: list[RecursoEntrada] | None = Field(default=None, max_length=20)
    adjuntos_obligatorios: bool | None = None


class SolicitudOrden(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, description="Todos los ids, en el orden deseado.")


# --------------------------
# Respuestas
# --------------------------
class RecursoRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    url: str


class ArchivoLeccionRespuesta(BaseModel):
    """Archivo subido a la lección. La URL para verlo se pide aparte porque vence."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: TipoArchivoLeccion
    titulo: str
    nombre_original: str
    tipo_mime: str
    tamano_bytes: int


class LeccionRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    modulo_id: uuid.UUID
    tipo: TipoLeccion
    titulo: str
    contenido: str
    url_video: str | None
    duracion_minutos: int | None
    orden: int
    recursos: list[RecursoRespuesta]
    archivos: list[ArchivoLeccionRespuesta] = Field(default_factory=list, validation_alias="archivos_listos")
    tiene_cuestionario: bool = False
    adjuntos_obligatorios: bool = False

    @computed_field
    @property
    def video_youtube_id(self) -> str | None:
        return extraer_id_youtube(self.url_video)


class ModuloRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    descripcion: str
    orden: int
    lecciones: list[LeccionRespuesta]


class CoDocenteRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    usuario: UsuarioResumen
    fecha_creacion: datetime


class CursoResumen(BaseModel):
    """Tarjeta del curso en "Mis cursos"."""

    id: uuid.UUID
    titulo: str
    resumen: str
    portada_url: str | None = None
    audiencia: AudienciaCurso
    estado: EstadoCurso
    propietario: UsuarioResumen
    mi_rol: RolEnCurso
    total_modulos: int
    total_lecciones: int
    fecha_actualizacion: datetime


class CursoDetalle(BaseModel):
    """Curso completo para el editor."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    resumen: str
    descripcion: str
    portada_url: str | None = None
    audiencia: AudienciaCurso
    modo_ruta: ModoRuta
    estado: EstadoCurso
    publicado_en: datetime | None
    fecha_creacion: datetime
    fecha_actualizacion: datetime
    propietario: UsuarioResumen
    co_docentes: list[CoDocenteRespuesta]
    modulos: list[ModuloRespuesta]
    mi_rol: RolEnCurso | None = None


# --------------------------
# Catálogo
# --------------------------
class CursoCatalogo(BaseModel):
    id: uuid.UUID
    titulo: str
    resumen: str
    portada_url: str | None = None
    audiencia: AudienciaCurso
    modo_ruta: ModoRuta
    docente: str
    docente_id: uuid.UUID
    docente_foto_url: str | None = None
    total_modulos: int
    total_lecciones: int
    publicado_en: datetime | None


class LeccionTemario(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    duracion_minutos: int | None
    url_video: str | None = Field(exclude=True)
    tiene_cuestionario: bool = False

    @computed_field
    @property
    def tiene_video(self) -> bool:
        return bool(self.url_video)


class ModuloTemario(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    descripcion: str
    lecciones: list[LeccionTemario]


class CursoCatalogoDetalle(CursoCatalogo):
    descripcion: str
    co_docentes: list[str]
    modulos: list[ModuloTemario]
    inscrito: bool = Field(default=False, description="El usuario ya está inscrito en el curso.")
    es_docente_del_curso: bool = Field(
        default=False, description="El usuario es propietario o co-docente; no puede inscribirse."
    )


class RespuestaListaCatalogo(BaseModel):
    elementos: list[CursoCatalogo]
    total: int
    pagina: int
    tamano_pagina: int


# --------------------------
# Archivos de lección (subida directa al almacenamiento)
# --------------------------
class SolicitudSubidaArchivo(BaseModel):
    tipo: TipoArchivoLeccion
    titulo: str = Field(min_length=1, max_length=150)
    nombre: str = Field(min_length=1, max_length=200, description="Nombre del archivo en el equipo del docente.")
    tipo_mime: str = Field(min_length=1, max_length=100, examples=["application/pdf", "video/mp4"])
    tamano_bytes: int = Field(gt=0)

    @field_validator("titulo", "nombre")
    @classmethod
    def _limpiar(cls, valor: str) -> str:
        valor = " ".join(valor.split())
        if not valor:
            raise ValueError("No puede estar vacío.")
        return valor


class SubidaArchivo(BaseModel):
    """Datos para que el navegador suba el archivo con un PUT y luego lo confirme."""

    archivo_id: uuid.UUID
    url_subida: str
    metodo: str = "PUT"
    cabeceras: dict[str, str]
    expira_en: datetime


class UrlArchivo(BaseModel):
    url: str
    tipo_mime: str
    expira_en: datetime
