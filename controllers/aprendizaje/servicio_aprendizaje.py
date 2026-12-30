"""Inscripción del estudiante, aula del curso y progreso por lección.

El progreso se calcula al vuelo contra las lecciones que existen hoy, así que si el
docente agrega o quita lecciones el porcentaje se ajusta solo.
"""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from controllers.notificaciones import servicio_notificaciones as notificaciones
from controllers.cursos.servicio_catalogo import filtros_visibilidad
from controllers.evaluaciones import archivos_entregas
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_aprendizaje import DocenteDelCurso, LeccionBloqueada, NoInscrito
from exceptions.excepciones_evaluaciones import CuestionarioPendiente, ExamenPendiente
from models.autenticacion.usuario import Usuario
from models.cursos.co_docente_curso import CoDocenteCurso
from models.cursos.curso import Curso, EstadoCurso, ModoRuta
from models.cursos.leccion import Leccion, TipoLeccion
from models.evaluaciones.entrega_examen import EntregaExamen, EstadoEntrega
from models.cursos.modulo_curso import ModuloCurso
from models.evaluaciones.intento_cuestionario import IntentoCuestionario
from models.seguimiento.certificado import Certificado
from models.seguimiento.inscripcion import Inscripcion
from models.seguimiento.progreso_leccion import ProgresoLeccion
from schemas.aprendizaje.esquemas_aprendizaje import (
    CursoAula,
    EntregaEstudiante,
    InscripcionResumen,
    LeccionAula,
    ModuloAula,
    ProgresoCurso,
)
from schemas.cursos.esquemas_cursos import ArchivoLeccionRespuesta, CursoCatalogo, RecursoRespuesta
from utils.fechas import ahora_utc
from utils.youtube import extraer_id_youtube

logger = logging.getLogger("novaclass.aprendizaje")


# --------------------------
# Utilidades
# --------------------------
def opciones_curso_completo():
    return (
        selectinload(Curso.propietario),
        selectinload(Curso.co_docentes).selectinload(CoDocenteCurso.usuario),
        selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.recursos),
        selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.archivos),
        selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.cuestionario),
    )


def lecciones_en_orden(curso: Curso) -> list[Leccion]:
    """Lecciones visibles para el estudiante, en el orden del temario."""
    return [leccion for modulo in curso.modulos for leccion in modulo.lecciones]


def completadas_de(sesion_bd: Session, inscripcion_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        sesion_bd.scalars(
            select(ProgresoLeccion.leccion_id).where(ProgresoLeccion.inscripcion_id == inscripcion_id)
        ).all()
    )


def lecciones_bloqueadas(curso: Curso, lecciones: list[Leccion], completadas: set[uuid.UUID]) -> set[uuid.UUID]:
    """En modo secuencial, una lección se abre cuando todas las anteriores están completadas."""
    if curso.modo_ruta != ModoRuta.SECUENCIAL:
        return set()
    bloqueadas: set[uuid.UUID] = set()
    pendiente_antes = False
    for leccion in lecciones:
        if pendiente_antes and leccion.id not in completadas:
            bloqueadas.add(leccion.id)
        if leccion.id not in completadas:
            pendiente_antes = True
    return bloqueadas


def cuestionario_aprobado(sesion_bd: Session, cuestionario_id: uuid.UUID, inscripcion_id: uuid.UUID) -> bool:
    return (
        sesion_bd.scalar(
            select(IntentoCuestionario.id)
            .where(
                IntentoCuestionario.cuestionario_id == cuestionario_id,
                IntentoCuestionario.inscripcion_id == inscripcion_id,
                IntentoCuestionario.aprobado.is_(True),
            )
            .limit(1)
        )
        is not None
    )


def ultimas_entregas(sesion_bd: Session, inscripcion_id: uuid.UUID) -> dict[uuid.UUID, EntregaExamen]:
    """Entrega más reciente de cada examen escrito, por lección."""
    entregas = sesion_bd.scalars(
        select(EntregaExamen)
        .options(selectinload(EntregaExamen.archivos))
        .where(EntregaExamen.inscripcion_id == inscripcion_id)
        .order_by(EntregaExamen.fecha_entrega)
    ).all()
    return {entrega.leccion_id: entrega for entrega in entregas}


def avisar_si_completo(sesion_bd: Session, inscripcion: Inscripcion) -> None:
    """Si con lo último que completó terminó el curso, avisa a sus docentes (una sola vez)."""
    curso = sesion_bd.scalar(select(Curso).options(*opciones_curso_completo()).where(Curso.id == inscripcion.curso_id))
    lecciones = lecciones_en_orden(curso)
    completadas = completadas_de(sesion_bd, inscripcion.id)
    if lecciones and all(leccion.id in completadas for leccion in lecciones):
        notificaciones.avisar_curso_aprobado(sesion_bd, curso, inscripcion.usuario, inscripcion.id)


def _progreso(lecciones: list[Leccion], completadas: set[uuid.UUID]) -> tuple[ProgresoCurso, uuid.UUID | None]:
    total = len(lecciones)
    hechas = sum(1 for leccion in lecciones if leccion.id in completadas)
    siguiente = next((leccion.id for leccion in lecciones if leccion.id not in completadas), None)
    porcentaje = round(hechas * 100 / total) if total else 0
    progreso = ProgresoCurso(
        lecciones_completadas=hechas,
        total_lecciones=total,
        porcentaje=porcentaje,
        completado=total > 0 and hechas == total,
    )
    return progreso, siguiente


def _tarjeta(curso: Curso, lecciones: list[Leccion]) -> CursoCatalogo:
    return CursoCatalogo(
        id=curso.id,
        titulo=curso.titulo,
        resumen=curso.resumen,
        portada_url=curso.portada_url,
        audiencia=curso.audiencia,
        modo_ruta=curso.modo_ruta,
        docente=curso.propietario.nombre_completo,
        docente_id=curso.propietario_id,
        docente_foto_url=curso.propietario.foto_url,
        total_modulos=sum(1 for modulo in curso.modulos if modulo.lecciones),
        total_lecciones=len(lecciones),
        publicado_en=curso.publicado_en,
    )


def obtener_inscripcion(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> tuple[Inscripcion, Curso]:
    """Inscripción vigente en un curso publicado, con el contenido cargado."""
    curso = sesion_bd.scalar(
        select(Curso)
        .options(*opciones_curso_completo())
        .where(Curso.id == curso_id, Curso.estado == EstadoCurso.PUBLICADO)
    )
    if curso is None:
        raise RecursoNoEncontrado("curso")
    inscripcion = sesion_bd.scalar(
        select(Inscripcion).where(Inscripcion.curso_id == curso_id, Inscripcion.usuario_id == usuario.id)
    )
    if inscripcion is None:
        raise NoInscrito()
    return inscripcion, curso


def armar_aula(sesion_bd: Session, inscripcion: Inscripcion, curso: Curso) -> CursoAula:
    lecciones = lecciones_en_orden(curso)
    completadas = completadas_de(sesion_bd, inscripcion.id)
    bloqueadas = lecciones_bloqueadas(curso, lecciones, completadas)
    progreso, siguiente = _progreso(lecciones, completadas)
    entregas = ultimas_entregas(sesion_bd, inscripcion.id)

    def leccion_aula(leccion: Leccion) -> LeccionAula:
        base = {
            "id": leccion.id,
            "tipo": leccion.tipo,
            "titulo": leccion.titulo,
            "duracion_minutos": leccion.duracion_minutos,
            "completada": leccion.id in completadas,
            "bloqueada": leccion.id in bloqueadas,
            "tiene_cuestionario": leccion.tiene_cuestionario,
        }
        if leccion.id in bloqueadas:
            return LeccionAula(**base)
        return LeccionAula(
            **base,
            contenido=leccion.contenido,
            video_youtube_id=extraer_id_youtube(leccion.url_video),
            recursos=[RecursoRespuesta.model_validate(recurso) for recurso in leccion.recursos],
            archivos=[ArchivoLeccionRespuesta.model_validate(archivo) for archivo in leccion.archivos_listos],
            adjuntos_obligatorios=leccion.adjuntos_obligatorios,
            entrega=(
                EntregaEstudiante.model_validate(entregas[leccion.id]) if leccion.id in entregas else None
            ),
        )

    return CursoAula(
        id=curso.id,
        titulo=curso.titulo,
        resumen=curso.resumen,
        portada_url=curso.portada_url,
        modo_ruta=curso.modo_ruta,
        docente=curso.propietario.nombre_completo,
        docente_id=curso.propietario_id,
        co_docentes=[registro.usuario.nombre_completo for registro in curso.co_docentes],
        fecha_inscripcion=inscripcion.fecha_inscripcion,
        progreso=progreso,
        siguiente_leccion_id=siguiente,
        certificado_codigo=sesion_bd.scalar(
            select(Certificado.codigo).where(
                Certificado.usuario_id == inscripcion.usuario_id, Certificado.curso_id == curso.id
            )
        ),
        modulos=[
            ModuloAula(
                id=modulo.id,
                titulo=modulo.titulo,
                descripcion=modulo.descripcion,
                lecciones=[leccion_aula(leccion) for leccion in modulo.lecciones],
            )
            for modulo in curso.modulos
            if modulo.lecciones
        ],
    )


# --------------------------
# Casos de uso
# --------------------------
def inscribirse(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> CursoAula:
    """Inscribe al usuario si el curso es visible para su rol. Repetirlo no duplica la inscripción."""
    curso = sesion_bd.scalar(
        select(Curso)
        .options(selectinload(Curso.co_docentes))
        .where(Curso.id == curso_id, *filtros_visibilidad(usuario))
    )
    if curso is None:
        raise RecursoNoEncontrado("curso")
    if curso.propietario_id == usuario.id or any(r.usuario_id == usuario.id for r in curso.co_docentes):
        raise DocenteDelCurso()

    existente = sesion_bd.scalar(
        select(Inscripcion.id).where(Inscripcion.curso_id == curso_id, Inscripcion.usuario_id == usuario.id)
    )
    if existente is None:
        sesion_bd.add(Inscripcion(curso_id=curso_id, usuario_id=usuario.id))
        sesion_bd.commit()
        logger.info("Inscripción creada curso_id=%s usuario_id=%s", curso_id, usuario.id)
        notificaciones.avisar_inscritos(sesion_bd, curso)
    return consultar_aula(sesion_bd, usuario, curso_id)


def cancelar_inscripcion(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> None:
    """Retira al usuario del curso y borra su progreso."""
    inscripcion = sesion_bd.scalar(
        select(Inscripcion).where(Inscripcion.curso_id == curso_id, Inscripcion.usuario_id == usuario.id)
    )
    if inscripcion is None:
        raise NoInscrito()
    adjuntos = archivos_entregas.rutas_de_archivos(sesion_bd, Inscripcion.id == inscripcion.id)
    sesion_bd.delete(inscripcion)
    sesion_bd.commit()
    archivos_entregas.borrar(adjuntos)
    logger.info("Inscripción cancelada curso_id=%s usuario_id=%s", curso_id, usuario.id)


def listar_mis_inscripciones(sesion_bd: Session, usuario: Usuario) -> list[InscripcionResumen]:
    """Cursos publicados en los que está inscrito, del más reciente en actividad al más antiguo."""
    inscripciones = sesion_bd.scalars(
        select(Inscripcion)
        .join(Curso, Curso.id == Inscripcion.curso_id)
        .options(
            selectinload(Inscripcion.curso).selectinload(Curso.propietario),
            selectinload(Inscripcion.curso).selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones),
        )
        .where(Inscripcion.usuario_id == usuario.id, Curso.estado == EstadoCurso.PUBLICADO)
        .order_by(Inscripcion.ultima_actividad.desc())
    ).all()

    completadas_por_inscripcion: dict[uuid.UUID, set[uuid.UUID]] = {}
    if inscripciones:
        filas = sesion_bd.execute(
            select(ProgresoLeccion.inscripcion_id, ProgresoLeccion.leccion_id).where(
                ProgresoLeccion.inscripcion_id.in_([inscripcion.id for inscripcion in inscripciones])
            )
        ).all()
        for inscripcion_id, leccion_id in filas:
            completadas_por_inscripcion.setdefault(inscripcion_id, set()).add(leccion_id)

    certificados = dict(
        sesion_bd.execute(
            select(Certificado.curso_id, Certificado.codigo).where(Certificado.usuario_id == usuario.id)
        ).all()
    )
    resultado = []
    for inscripcion in inscripciones:
        lecciones = lecciones_en_orden(inscripcion.curso)
        progreso, siguiente = _progreso(lecciones, completadas_por_inscripcion.get(inscripcion.id, set()))
        resultado.append(
            InscripcionResumen(
                curso=_tarjeta(inscripcion.curso, lecciones),
                fecha_inscripcion=inscripcion.fecha_inscripcion,
                ultima_actividad=inscripcion.ultima_actividad,
                progreso=progreso,
                siguiente_leccion_id=siguiente,
                certificado_codigo=certificados.get(inscripcion.curso_id),
            )
        )
    return resultado


def consultar_aula(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> CursoAula:
    inscripcion, curso = obtener_inscripcion(sesion_bd, usuario, curso_id)
    return armar_aula(sesion_bd, inscripcion, curso)


def marcar_leccion(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, completada: bool
) -> CursoAula:
    """Marca o desmarca una lección.

    En modo secuencial no se puede completar una lección bloqueada. Un cuestionario solo se
    completa después de aprobarlo, y un examen escrito cuando el docente aprueba la entrega.
    """
    inscripcion, curso = obtener_inscripcion(sesion_bd, usuario, curso_id)
    lecciones = lecciones_en_orden(curso)
    leccion = next((item for item in lecciones if item.id == leccion_id), None)
    if leccion is None:
        raise RecursoNoEncontrado("lección")

    registro = sesion_bd.get(ProgresoLeccion, (inscripcion.id, leccion_id))
    if completada and registro is None:
        completadas = completadas_de(sesion_bd, inscripcion.id)
        if leccion_id in lecciones_bloqueadas(curso, lecciones, completadas):
            raise LeccionBloqueada()
        if leccion.tipo == TipoLeccion.CUESTIONARIO or leccion.cuestionario is not None:
            if leccion.cuestionario is None or not cuestionario_aprobado(
                sesion_bd, leccion.cuestionario.id, inscripcion.id
            ):
                raise CuestionarioPendiente()
        if leccion.tipo == TipoLeccion.EXAMEN_ESCRITO:
            ultima = ultimas_entregas(sesion_bd, inscripcion.id).get(leccion.id)
            if ultima is None or ultima.estado != EstadoEntrega.APROBADA:
                raise ExamenPendiente()
        sesion_bd.add(ProgresoLeccion(inscripcion_id=inscripcion.id, leccion_id=leccion_id))
    elif not completada and registro is not None:
        sesion_bd.delete(registro)
    inscripcion.ultima_actividad = ahora_utc()
    sesion_bd.commit()
    if completada and registro is None:
        avisar_si_completo(sesion_bd, inscripcion)
    return armar_aula(sesion_bd, inscripcion, curso)
