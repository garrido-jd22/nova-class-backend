"""Cuestionarios del lado del estudiante: verlos, responderlos y recibir la nota al instante.

La nota es el porcentaje de preguntas acertadas. En opción múltiple una pregunta cuenta como
acertada solo si se marcan exactamente las opciones correctas. Al aprobar, la lección queda
completada sola.
"""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from controllers.notificaciones import servicio_notificaciones as notificaciones
from controllers.aprendizaje.servicio_aprendizaje import (
    avisar_si_completo,
    completadas_de,
    lecciones_bloqueadas,
    lecciones_en_orden,
    obtener_inscripcion,
)
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_aprendizaje import LeccionBloqueada
from exceptions.excepciones_evaluaciones import RespuestaInvalida, SinIntentosDisponibles
from models.autenticacion.usuario import Usuario
from models.evaluaciones.cuestionario import Cuestionario, PreguntaCuestionario, TipoPregunta
from models.evaluaciones.intento_cuestionario import IntentoCuestionario, RespuestaIntento
from models.seguimiento.inscripcion import Inscripcion
from models.seguimiento.progreso_leccion import ProgresoLeccion
from schemas.evaluaciones.esquemas_evaluaciones import (
    CorreccionPregunta,
    CuestionarioEstudiante,
    IntentoResumen,
    PreguntaEstudiante,
    RespuestaIntentoCuestionario,
    ResultadoIntento,
    SolicitudIntento,
)
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.evaluaciones")


def _contexto(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID
) -> tuple[Inscripcion, Cuestionario]:
    """Inscripción y cuestionario de una lección abierta para el estudiante."""
    inscripcion, curso = obtener_inscripcion(sesion_bd, usuario, curso_id)
    lecciones = lecciones_en_orden(curso)
    leccion = next((item for item in lecciones if item.id == leccion_id), None)
    if leccion is None:
        raise RecursoNoEncontrado("lección")
    if leccion.id in lecciones_bloqueadas(curso, lecciones, completadas_de(sesion_bd, inscripcion.id)):
        raise LeccionBloqueada()
    if leccion.cuestionario is None:
        raise RecursoNoEncontrado("cuestionario")
    cuestionario = sesion_bd.scalar(
        select(Cuestionario)
        .options(selectinload(Cuestionario.preguntas).selectinload(PreguntaCuestionario.opciones))
        .where(Cuestionario.id == leccion.cuestionario.id)
    )
    return inscripcion, cuestionario


def _corregir(
    cuestionario: Cuestionario, elegidas: dict[uuid.UUID, set[uuid.UUID]]
) -> tuple[int, list[CorreccionPregunta]]:
    aciertos = 0
    correcciones = []
    for pregunta in cuestionario.preguntas:
        correctas = {opcion.id for opcion in pregunta.opciones if opcion.es_correcta}
        marcadas = elegidas.get(pregunta.id, set())
        acertada = marcadas == correctas
        aciertos += acertada
        correcciones.append(
            CorreccionPregunta(
                pregunta_id=pregunta.id,
                correcta=acertada,
                opciones_elegidas=[opcion.id for opcion in pregunta.opciones if opcion.id in marcadas],
                opciones_correctas=(
                    [opcion.id for opcion in pregunta.opciones if opcion.es_correcta]
                    if cuestionario.mostrar_respuestas
                    else None
                ),
                explicacion=(pregunta.explicacion or None) if cuestionario.mostrar_respuestas else None,
            )
        )
    return aciertos, correcciones


def _ultimo_resultado(
    sesion_bd: Session, cuestionario: Cuestionario, intento: IntentoCuestionario | None
) -> ResultadoIntento | None:
    """Corrección del último intento, salvo que el docente haya cambiado el cuestionario después.

    Guardar el cuestionario crea preguntas y opciones nuevas, así que un intento anterior ya no
    coincide con ninguna opción vigente.
    """
    if intento is None:
        return None
    pregunta_de_opcion = {
        opcion.id: pregunta.id for pregunta in cuestionario.preguntas for opcion in pregunta.opciones
    }
    elegidas: dict[uuid.UUID, set[uuid.UUID]] = {}
    for opcion_id in sesion_bd.scalars(
        select(RespuestaIntento.opcion_id).where(RespuestaIntento.intento_id == intento.id)
    ):
        if opcion_id in pregunta_de_opcion:
            elegidas.setdefault(pregunta_de_opcion[opcion_id], set()).add(opcion_id)
    if not elegidas:
        return None
    _, correcciones = _corregir(cuestionario, elegidas)
    return ResultadoIntento(intento=IntentoResumen.model_validate(intento), preguntas=correcciones)


def _estado(sesion_bd: Session, cuestionario: Cuestionario, inscripcion: Inscripcion) -> CuestionarioEstudiante:
    intentos = sesion_bd.scalars(
        select(IntentoCuestionario)
        .where(
            IntentoCuestionario.cuestionario_id == cuestionario.id,
            IntentoCuestionario.inscripcion_id == inscripcion.id,
        )
        .order_by(IntentoCuestionario.fecha.desc())
    ).all()
    usados = len(intentos)
    restantes = None if cuestionario.intentos_maximos is None else max(cuestionario.intentos_maximos - usados, 0)
    return CuestionarioEstudiante(
        id=cuestionario.id,
        leccion_id=cuestionario.leccion_id,
        instrucciones=cuestionario.instrucciones,
        puntaje_aprobacion=cuestionario.puntaje_aprobacion,
        intentos_maximos=cuestionario.intentos_maximos,
        intentos_usados=usados,
        intentos_restantes=restantes,
        aprobado=any(intento.aprobado for intento in intentos),
        mejor_puntaje=max((intento.puntaje for intento in intentos), default=None),
        preguntas=[PreguntaEstudiante.model_validate(pregunta) for pregunta in cuestionario.preguntas],
        ultimo_resultado=_ultimo_resultado(sesion_bd, cuestionario, intentos[0] if intentos else None),
    )


def consultar_cuestionario(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID
) -> CuestionarioEstudiante:
    inscripcion, cuestionario = _contexto(sesion_bd, usuario, curso_id, leccion_id)
    return _estado(sesion_bd, cuestionario, inscripcion)


def presentar_intento(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, datos: SolicitudIntento
) -> RespuestaIntentoCuestionario:
    inscripcion, cuestionario = _contexto(sesion_bd, usuario, curso_id, leccion_id)

    if cuestionario.intentos_maximos is not None:
        usados = len(
            sesion_bd.scalars(
                select(IntentoCuestionario.id).where(
                    IntentoCuestionario.cuestionario_id == cuestionario.id,
                    IntentoCuestionario.inscripcion_id == inscripcion.id,
                )
            ).all()
        )
        if usados >= cuestionario.intentos_maximos:
            raise SinIntentosDisponibles()

    preguntas = {pregunta.id: pregunta for pregunta in cuestionario.preguntas}
    elegidas: dict[uuid.UUID, set[uuid.UUID]] = {}
    for respuesta in datos.respuestas:
        pregunta = preguntas.get(respuesta.pregunta_id)
        if pregunta is None or respuesta.pregunta_id in elegidas:
            raise RespuestaInvalida()
        validas = {opcion.id for opcion in pregunta.opciones}
        marcadas = set(respuesta.opciones)
        if not marcadas <= validas:
            raise RespuestaInvalida()
        if pregunta.tipo != TipoPregunta.OPCION_MULTIPLE and len(marcadas) != 1:
            raise RespuestaInvalida("Marca una sola opción en las preguntas de única respuesta.")
        elegidas[pregunta.id] = marcadas

    aciertos, correcciones = _corregir(cuestionario, elegidas)
    total = len(cuestionario.preguntas)
    puntaje = round(aciertos * 100 / total) if total else 0
    intento = IntentoCuestionario(
        cuestionario_id=cuestionario.id,
        inscripcion_id=inscripcion.id,
        puntaje=puntaje,
        aciertos=aciertos,
        total_preguntas=total,
        aprobado=puntaje >= cuestionario.puntaje_aprobacion,
        respuestas=[RespuestaIntento(opcion_id=opcion_id) for ids in elegidas.values() for opcion_id in ids],
    )
    sesion_bd.add(intento)

    completada = sesion_bd.get(ProgresoLeccion, (inscripcion.id, leccion_id)) is not None
    recien_completada = intento.aprobado and not completada
    if recien_completada:
        sesion_bd.add(ProgresoLeccion(inscripcion_id=inscripcion.id, leccion_id=leccion_id))
        completada = True
    inscripcion.ultima_actividad = ahora_utc()
    sesion_bd.commit()
    if recien_completada:
        avisar_si_completo(sesion_bd, inscripcion)
    elif not intento.aprobado:
        notificaciones.avisar_cuestionario_reprobado(
            sesion_bd,
            inscripcion.curso,
            inscripcion.usuario,
            cuestionario.leccion.titulo,
            puntaje,
            clave=f"reprobo:{cuestionario.id}:{inscripcion.id}:{ahora_utc().date().isoformat()}",
        )
    logger.info(
        "Intento de cuestionario cuestionario_id=%s inscripcion_id=%s puntaje=%s aprobado=%s",
        cuestionario.id,
        inscripcion.id,
        puntaje,
        intento.aprobado,
    )
    return RespuestaIntentoCuestionario(
        resultado=ResultadoIntento(intento=IntentoResumen.model_validate(intento), preguntas=correcciones),
        cuestionario=_estado(sesion_bd, cuestionario, inscripcion),
        leccion_completada=completada,
    )
