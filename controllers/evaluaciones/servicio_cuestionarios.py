"""Cuestionarios del lado del docente: crear, reemplazar, borrar y ver resultados."""

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from controllers.cursos.servicio_permisos_curso import obtener_curso_editable
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_evaluaciones import TipoContenidoInvalido
from models.autenticacion.usuario import Usuario
from models.cursos.curso import Curso
from models.cursos.leccion import Leccion, TipoLeccion
from models.cursos.modulo_curso import ModuloCurso
from models.evaluaciones.cuestionario import Cuestionario, OpcionPregunta, PreguntaCuestionario
from models.evaluaciones.intento_cuestionario import IntentoCuestionario
from models.seguimiento.inscripcion import Inscripcion
from schemas.evaluaciones.esquemas_evaluaciones import (
    CuestionarioDocente,
    ResultadoEstudiante,
    ResultadosCuestionario,
    SolicitudCuestionario,
)
from schemas.usuarios.esquemas_usuarios import UsuarioResumen
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.evaluaciones")


def _leccion_editable(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID) -> tuple[Curso, Leccion]:
    curso, _ = obtener_curso_editable(sesion_bd, curso_id, usuario)
    leccion = sesion_bd.scalar(
        select(Leccion)
        .join(ModuloCurso)
        .options(
            selectinload(Leccion.cuestionario)
            .selectinload(Cuestionario.preguntas)
            .selectinload(PreguntaCuestionario.opciones)
        )
        .where(Leccion.id == leccion_id, ModuloCurso.curso_id == curso.id)
        .execution_options(populate_existing=True)
    )
    if leccion is None:
        raise RecursoNoEncontrado("lección")
    return curso, leccion


def _a_respuesta(sesion_bd: Session, cuestionario: Cuestionario) -> CuestionarioDocente:
    total = sesion_bd.scalar(
        select(func.count(IntentoCuestionario.id)).where(IntentoCuestionario.cuestionario_id == cuestionario.id)
    )
    return CuestionarioDocente.model_validate(cuestionario).model_copy(update={"total_intentos": total or 0})


def consultar_cuestionario(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID
) -> CuestionarioDocente:
    _, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    if leccion.cuestionario is None:
        raise RecursoNoEncontrado("cuestionario")
    return _a_respuesta(sesion_bd, leccion.cuestionario)


def guardar_cuestionario(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, datos: SolicitudCuestionario
) -> tuple[CuestionarioDocente, bool]:
    """Crea el cuestionario o reemplaza el existente. Devuelve también si fue creado.

    Las preguntas se reemplazan completas. Los intentos ya presentados conservan su nota.
    """
    curso, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    if leccion.tipo != TipoLeccion.CUESTIONARIO:
        raise TipoContenidoInvalido("Los cuestionarios son un elemento propio del contenido: agrégalo como cuestionario.")
    cuestionario = leccion.cuestionario
    creado = cuestionario is None
    if creado:
        cuestionario = Cuestionario()
        leccion.cuestionario = cuestionario
    cuestionario.instrucciones = datos.instrucciones.strip()
    cuestionario.puntaje_aprobacion = datos.puntaje_aprobacion
    cuestionario.intentos_maximos = datos.intentos_maximos
    cuestionario.mostrar_respuestas = datos.mostrar_respuestas
    cuestionario.preguntas = [
        PreguntaCuestionario(
            enunciado=pregunta.enunciado,
            tipo=pregunta.tipo,
            explicacion=pregunta.explicacion.strip(),
            orden=indice,
            opciones=[
                OpcionPregunta(texto=opcion.texto, es_correcta=opcion.es_correcta, orden=orden)
                for orden, opcion in enumerate(pregunta.opciones)
            ],
        )
        for indice, pregunta in enumerate(datos.preguntas)
    ]
    cuestionario.fecha_actualizacion = ahora_utc()
    curso.fecha_actualizacion = ahora_utc()
    sesion_bd.commit()
    logger.info("Cuestionario guardado leccion_id=%s preguntas=%s", leccion.id, len(datos.preguntas))
    return consultar_cuestionario(sesion_bd, usuario, curso_id, leccion_id), creado


def eliminar_cuestionario(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID) -> None:
    curso, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    if leccion.cuestionario is None:
        raise RecursoNoEncontrado("cuestionario")
    sesion_bd.delete(leccion.cuestionario)
    curso.fecha_actualizacion = ahora_utc()
    sesion_bd.commit()
    logger.info("Cuestionario eliminado leccion_id=%s", leccion.id)


def consultar_resultados(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID
) -> ResultadosCuestionario:
    """Mejor nota de cada estudiante inscrito que presentó el cuestionario."""
    curso, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    cuestionario = leccion.cuestionario
    if cuestionario is None:
        raise RecursoNoEncontrado("cuestionario")

    total_inscritos = sesion_bd.scalar(select(func.count(Inscripcion.id)).where(Inscripcion.curso_id == curso.id))
    inscripciones = {
        inscripcion.id: inscripcion
        for inscripcion in sesion_bd.scalars(
            select(Inscripcion).options(selectinload(Inscripcion.usuario)).where(Inscripcion.curso_id == curso.id)
        )
    }
    filas = sesion_bd.execute(
        select(
            IntentoCuestionario.inscripcion_id,
            func.count(IntentoCuestionario.id),
            func.max(IntentoCuestionario.puntaje),
            func.max(IntentoCuestionario.fecha),
        )
        .where(IntentoCuestionario.cuestionario_id == cuestionario.id)
        .group_by(IntentoCuestionario.inscripcion_id)
    ).all()

    estudiantes = [
        ResultadoEstudiante(
            estudiante=UsuarioResumen.model_validate(inscripciones[inscripcion_id].usuario),
            intentos=intentos,
            mejor_puntaje=mejor,
            aprobado=mejor >= cuestionario.puntaje_aprobacion,
            ultimo_intento=ultimo,
        )
        for inscripcion_id, intentos, mejor, ultimo in filas
        if inscripcion_id in inscripciones
    ]
    estudiantes.sort(key=lambda resultado: (-resultado.mejor_puntaje, resultado.estudiante.nombre_completo))
    return ResultadosCuestionario(
        puntaje_aprobacion=cuestionario.puntaje_aprobacion,
        total_inscritos=total_inscritos or 0,
        presentaron=len(estudiantes),
        aprobaron=sum(1 for resultado in estudiantes if resultado.aprobado),
        estudiantes=estudiantes,
    )
