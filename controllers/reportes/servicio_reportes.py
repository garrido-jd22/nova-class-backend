"""Reporte del curso: avance por lección, cuestionarios y alertas tempranas."""

import uuid
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from controllers.aprendizaje.servicio_aprendizaje import lecciones_en_orden, opciones_curso_completo
from controllers.comunidad.servicio_comunidad import listar_preguntas_pendientes
from controllers.cursos.servicio_permisos_curso import obtener_curso_editable
from controllers.evaluaciones.servicio_entregas import contar_pendientes
from models.autenticacion.usuario import Usuario
from models.comunidad.mensaje_leccion import MensajeLeccion
from models.cursos.curso import Curso
from models.evaluaciones.cuestionario import Cuestionario, OpcionPregunta, PreguntaCuestionario
from models.evaluaciones.intento_cuestionario import IntentoCuestionario, RespuestaIntento
from models.seguimiento.certificado import Certificado
from models.seguimiento.inscripcion import Inscripcion
from models.seguimiento.progreso_leccion import ProgresoLeccion
from schemas.reportes.esquemas_reportes import (
    AvanceLeccion,
    EstadisticaPregunta,
    EstudianteReporte,
    ReporteCuestionario,
    ReporteCurso,
    ResumenCurso,
)
from utils.fechas import ahora_utc, asegurar_utc

DIAS_INACTIVIDAD = 14
DIAS_ACTIVO = 7
MINIMO_RESPUESTAS_DIFICIL = 3
UMBRAL_DIFICIL = 50


def _porcentaje(parte: int, total: int) -> int:
    return round(parte * 100 / total) if total else 0


def _estadisticas_preguntas(sesion_bd: Session, cuestionario: Cuestionario) -> list[EstadisticaPregunta]:
    """Porcentaje de acierto por pregunta: acierta quien marca exactamente las opciones correctas."""
    correctas = {p.id: {o.id for o in p.opciones if o.es_correcta} for p in cuestionario.preguntas}
    marcadas: dict[tuple[uuid.UUID, uuid.UUID], set[uuid.UUID]] = defaultdict(set)
    filas = sesion_bd.execute(
        select(RespuestaIntento.intento_id, OpcionPregunta.pregunta_id, RespuestaIntento.opcion_id)
        .join(OpcionPregunta, OpcionPregunta.id == RespuestaIntento.opcion_id)
        .join(IntentoCuestionario, IntentoCuestionario.id == RespuestaIntento.intento_id)
        .where(IntentoCuestionario.cuestionario_id == cuestionario.id)
    ).all()
    for intento_id, pregunta_id, opcion_id in filas:
        marcadas[(intento_id, pregunta_id)].add(opcion_id)

    respuestas: dict[uuid.UUID, int] = defaultdict(int)
    aciertos: dict[uuid.UUID, int] = defaultdict(int)
    for (_, pregunta_id), opciones in marcadas.items():
        respuestas[pregunta_id] += 1
        if opciones == correctas.get(pregunta_id):
            aciertos[pregunta_id] += 1

    resultado = []
    for pregunta in cuestionario.preguntas:
        total = respuestas[pregunta.id]
        porcentaje = _porcentaje(aciertos[pregunta.id], total)
        resultado.append(
            EstadisticaPregunta(
                pregunta_id=pregunta.id,
                enunciado=pregunta.enunciado,
                respuestas=total,
                porcentaje_acierto=porcentaje,
                dificil=total >= MINIMO_RESPUESTAS_DIFICIL and porcentaje < UMBRAL_DIFICIL,
            )
        )
    return resultado


def consultar_reporte(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> ReporteCurso:
    obtener_curso_editable(sesion_bd, curso_id, usuario)
    curso = sesion_bd.scalar(select(Curso).options(*opciones_curso_completo()).where(Curso.id == curso_id))
    lecciones = lecciones_en_orden(curso)
    ids_lecciones = {leccion.id for leccion in lecciones}
    ahora = ahora_utc()

    inscripciones = sesion_bd.scalars(
        select(Inscripcion).options(selectinload(Inscripcion.usuario)).where(Inscripcion.curso_id == curso_id)
    ).all()
    completadas: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if inscripciones:
        for inscripcion_id, leccion_id in sesion_bd.execute(
            select(ProgresoLeccion.inscripcion_id, ProgresoLeccion.leccion_id).where(
                ProgresoLeccion.inscripcion_id.in_([i.id for i in inscripciones])
            )
        ):
            if leccion_id in ids_lecciones:
                completadas[inscripcion_id].add(leccion_id)
    con_certificado = set(
        sesion_bd.scalars(select(Certificado.usuario_id).where(Certificado.curso_id == curso_id)).all()
    )

    # Estudiantes y alertas de inactividad
    estudiantes = []
    for inscripcion in inscripciones:
        hechas = len(completadas[inscripcion.id])
        porcentaje = _porcentaje(hechas, len(lecciones))
        completado = bool(lecciones) and hechas == len(lecciones)
        ultima = asegurar_utc(inscripcion.ultima_actividad)
        dias = max(0, (ahora - ultima).days)
        estudiantes.append(
            EstudianteReporte(
                id=inscripcion.usuario.id,
                nombre_completo=inscripcion.usuario.nombre_completo,
                foto_url=inscripcion.usuario.foto_url,
                porcentaje=porcentaje,
                completado=completado,
                certificado=inscripcion.usuario_id in con_certificado,
                fecha_inscripcion=inscripcion.fecha_inscripcion,
                ultima_actividad=inscripcion.ultima_actividad,
                dias_sin_actividad=dias,
                inactivo=not completado and dias >= DIAS_INACTIVIDAD,
            )
        )
    estudiantes.sort(key=lambda e: (not e.inactivo, e.completado, e.porcentaje, -e.dias_sin_actividad))

    # Avance y conversación por lección
    por_leccion: dict[uuid.UUID, int] = defaultdict(int)
    for hechas in completadas.values():
        for leccion_id in hechas:
            por_leccion[leccion_id] += 1
    mensajes = dict(
        sesion_bd.execute(
            select(MensajeLeccion.leccion_id, func.count(MensajeLeccion.id))
            .where(MensajeLeccion.curso_id == curso_id, MensajeLeccion.padre_id.is_(None))
            .group_by(MensajeLeccion.leccion_id)
        ).all()
    )
    total = len(inscripciones)
    avance = [
        AvanceLeccion(
            leccion_id=leccion.id,
            titulo=leccion.titulo,
            modulo=leccion.modulo.titulo,
            completaron=por_leccion[leccion.id],
            porcentaje=_porcentaje(por_leccion[leccion.id], total),
            mensajes=mensajes.get(leccion.id, 0),
        )
        for leccion in lecciones
    ]

    # Cuestionarios
    cuestionarios = sesion_bd.scalars(
        select(Cuestionario)
        .options(selectinload(Cuestionario.preguntas).selectinload(PreguntaCuestionario.opciones))
        .where(Cuestionario.leccion_id.in_(ids_lecciones))
    ).all()
    titulos = {leccion.id: leccion.titulo for leccion in lecciones}
    orden = {leccion.id: i for i, leccion in enumerate(lecciones)}
    reportes_cuestionario = []
    for cuestionario in sorted(cuestionarios, key=lambda c: orden[c.leccion_id]):
        mejores = sesion_bd.execute(
            select(func.max(IntentoCuestionario.puntaje))
            .where(IntentoCuestionario.cuestionario_id == cuestionario.id)
            .group_by(IntentoCuestionario.inscripcion_id)
        ).scalars().all()
        reportes_cuestionario.append(
            ReporteCuestionario(
                leccion_id=cuestionario.leccion_id,
                leccion_titulo=titulos[cuestionario.leccion_id],
                puntaje_aprobacion=cuestionario.puntaje_aprobacion,
                presentaron=len(mejores),
                aprobaron=sum(1 for m in mejores if m >= cuestionario.puntaje_aprobacion),
                promedio_mejor_puntaje=round(sum(mejores) / len(mejores)) if mejores else None,
                preguntas=_estadisticas_preguntas(sesion_bd, cuestionario),
            )
        )

    pendientes = listar_preguntas_pendientes(sesion_bd, usuario)
    resumen = ResumenCurso(
        inscritos=total,
        activos_7_dias=sum(1 for e in estudiantes if e.dias_sin_actividad < DIAS_ACTIVO),
        completaron=sum(1 for e in estudiantes if e.completado),
        certificados=sum(1 for e in estudiantes if e.certificado),
        progreso_promedio=round(sum(e.porcentaje for e in estudiantes) / total) if total else 0,
        preguntas_sin_responder=sum(1 for p in pendientes.preguntas if p.curso_id == curso_id),
        entregas_por_revisar=contar_pendientes(sesion_bd, curso.id),
    )
    return ReporteCurso(
        curso_id=curso.id,
        titulo=curso.titulo,
        dias_para_inactividad=DIAS_INACTIVIDAD,
        resumen=resumen,
        lecciones=avance,
        cuestionarios=reportes_cuestionario,
        estudiantes=estudiantes,
    )
