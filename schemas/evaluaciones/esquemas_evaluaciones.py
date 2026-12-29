"""Contratos de evaluaciones: cuestionarios (edición, intentos y resultados) y revisión de exámenes escritos."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from models.evaluaciones.cuestionario import TipoPregunta
from models.evaluaciones.entrega_examen import EstadoEntrega
from schemas.aprendizaje.esquemas_aprendizaje import ArchivoEntregaRespuesta
from schemas.cursos.esquemas_cursos import limpiar_texto
from schemas.usuarios.esquemas_usuarios import UsuarioResumen

TextoOpcion = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(limpiar_texto)]
Enunciado = Annotated[str, Field(min_length=3, max_length=2000), AfterValidator(limpiar_texto)]


# --------------------------
# Docente
# --------------------------
class OpcionEntrada(BaseModel):
    texto: TextoOpcion = Field(examples=["La capacidad del cerebro para reorganizarse"])
    es_correcta: bool = False


class PreguntaEntrada(BaseModel):
    enunciado: Enunciado = Field(examples=["¿Qué es la neuroplasticidad?"])
    tipo: TipoPregunta = TipoPregunta.OPCION_UNICA
    explicacion: str = Field(
        default="", max_length=2000, description="Se muestra al estudiante después de responder."
    )
    opciones: list[OpcionEntrada] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def validar_opciones(self) -> "PreguntaEntrada":
        correctas = sum(1 for opcion in self.opciones if opcion.es_correcta)
        if self.tipo == TipoPregunta.VERDADERO_FALSO and len(self.opciones) != 2:
            raise ValueError("Una pregunta de verdadero o falso lleva exactamente 2 opciones.")
        if self.tipo == TipoPregunta.OPCION_MULTIPLE:
            if correctas < 1:
                raise ValueError("Marca al menos una opción correcta.")
        elif correctas != 1:
            raise ValueError("Marca exactamente una opción correcta.")
        textos = [opcion.texto.casefold() for opcion in self.opciones]
        if len(set(textos)) != len(textos):
            raise ValueError("Las opciones de una pregunta no se pueden repetir.")
        return self


class SolicitudCuestionario(BaseModel):
    """Crea o reemplaza el cuestionario completo de una lección."""

    instrucciones: str = Field(default="", max_length=5000)
    puntaje_aprobacion: int = Field(default=70, ge=1, le=100, description="Porcentaje mínimo para aprobar.")
    intentos_maximos: int | None = Field(
        default=None, ge=1, le=20, description="Vacío para intentos ilimitados."
    )
    mostrar_respuestas: bool = Field(
        default=True, description="Al terminar, mostrar al estudiante las respuestas correctas y la explicación."
    )
    preguntas: list[PreguntaEntrada] = Field(min_length=1, max_length=50)


class OpcionDocente(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    texto: str
    es_correcta: bool


class PreguntaDocente(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    enunciado: str
    tipo: TipoPregunta
    explicacion: str
    opciones: list[OpcionDocente]


class CuestionarioDocente(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    leccion_id: uuid.UUID
    instrucciones: str
    puntaje_aprobacion: int
    intentos_maximos: int | None
    mostrar_respuestas: bool
    preguntas: list[PreguntaDocente]
    total_intentos: int = Field(default=0, description="Intentos ya presentados por los estudiantes.")


class ResultadoEstudiante(BaseModel):
    estudiante: UsuarioResumen
    intentos: int
    mejor_puntaje: int
    aprobado: bool
    ultimo_intento: datetime


class ResultadosCuestionario(BaseModel):
    puntaje_aprobacion: int
    total_inscritos: int
    presentaron: int
    aprobaron: int
    estudiantes: list[ResultadoEstudiante]


# --------------------------
# Estudiante
# --------------------------
class OpcionEstudiante(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    texto: str


class PreguntaEstudiante(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    enunciado: str
    tipo: TipoPregunta
    opciones: list[OpcionEstudiante]


class IntentoResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    puntaje: int
    aciertos: int
    total_preguntas: int
    aprobado: bool
    fecha: datetime


class CorreccionPregunta(BaseModel):
    pregunta_id: uuid.UUID
    correcta: bool
    opciones_elegidas: list[uuid.UUID]
    opciones_correctas: list[uuid.UUID] | None = Field(
        default=None, description="Solo si el docente decidió mostrar las respuestas."
    )
    explicacion: str | None = None


class ResultadoIntento(BaseModel):
    intento: IntentoResumen
    preguntas: list[CorreccionPregunta]


class CuestionarioEstudiante(BaseModel):
    id: uuid.UUID
    leccion_id: uuid.UUID
    instrucciones: str
    puntaje_aprobacion: int
    intentos_maximos: int | None
    intentos_usados: int
    intentos_restantes: int | None = Field(description="null si son ilimitados.")
    aprobado: bool
    mejor_puntaje: int | None
    preguntas: list[PreguntaEstudiante]
    ultimo_resultado: ResultadoIntento | None = Field(
        default=None, description="Corrección del último intento, para mostrarla al volver a la lección."
    )


class RespuestaEntrada(BaseModel):
    pregunta_id: uuid.UUID
    opciones: list[uuid.UUID] = Field(min_length=1, max_length=8)


class SolicitudIntento(BaseModel):
    respuestas: list[RespuestaEntrada] = Field(min_length=1, max_length=50)


class RespuestaIntentoCuestionario(BaseModel):
    """Resultado del intento junto con el estado actualizado del cuestionario."""

    resultado: ResultadoIntento
    cuestionario: CuestionarioEstudiante
    leccion_completada: bool


# --------------------------
# Exámenes escritos (revisión del docente)
# --------------------------
class EntregaDocente(BaseModel):
    """Entrega de un estudiante, como la ve el docente para revisarla."""

    id: uuid.UUID
    leccion_id: uuid.UUID
    leccion_titulo: str
    estudiante: UsuarioResumen
    intento: int = Field(description="Número de la entrega de este estudiante en este examen (1, 2...).")
    texto: str
    estado: EstadoEntrega
    comentario: str
    revisado_por: str | None
    fecha_entrega: datetime
    fecha_revision: datetime | None
    archivos: list[ArchivoEntregaRespuesta]


class SolicitudRevisarEntrega(BaseModel):
    aprobada: bool
    comentario: str = Field(default="", max_length=5000, description="Obligatorio si la entrega se desaprueba.")

    @model_validator(mode="after")
    def _comentario_al_desaprobar(self):
        self.comentario = self.comentario.strip()
        if not self.aprobada and not self.comentario:
            raise ValueError("Explica al estudiante por qué se desaprueba la entrega.")
        return self
