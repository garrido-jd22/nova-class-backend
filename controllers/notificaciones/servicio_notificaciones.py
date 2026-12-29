"""Notificaciones dentro de la plataforma (la campana).

Quién recibe qué:
- Administrador: solo las solicitudes para ser docente.
- Estudiante y padre: cursos nuevos para su rol, contenido nuevo en sus cursos, recordatorios
  de cursos sin terminar y la revisión de sus exámenes escritos.
- Docente: lo mismo que el estudiante y, de sus cursos, cuándo pasan de 10 (25, 50...) inscritos,
  quién aprobó el curso, quién no aprobó un cuestionario y qué entregas esperan revisión.

Crear un aviso nunca debe romper la acción que lo origina: si falla, se registra y se sigue.
"""

import logging
import uuid
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from models.autenticacion.usuario import RolUsuario, Usuario
from models.cursos.co_docente_curso import CoDocenteCurso
from models.cursos.curso import AudienciaCurso, Curso
from models.notificaciones.notificacion import Notificacion, TipoNotificacion
from models.seguimiento.inscripcion import Inscripcion
from schemas.notificaciones.esquemas_notificaciones import ListaNotificaciones, NotificacionRespuesta
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.notificaciones")

UMBRALES_INSCRITOS = (10, 25, 50, 100, 250, 500, 1000)
DIAS_PARA_RECORDATORIO = 7
ROLES_POR_AUDIENCIA = {
    AudienciaCurso.ESTUDIANTES: (RolUsuario.ESTUDIANTE, RolUsuario.PADRE),
    AudienciaCurso.DOCENTES: (RolUsuario.DOCENTE,),
    AudienciaCurso.TODOS: (RolUsuario.ESTUDIANTE, RolUsuario.PADRE, RolUsuario.DOCENTE),
}

# Rutas del frontend a las que lleva cada aviso.
ENLACE_SOLICITUDES = "/admin/solicitudes"


def enlace_catalogo(curso_id: uuid.UUID) -> str:
    return f"/cursos/{curso_id}"


def enlace_aula(curso_id: uuid.UUID) -> str:
    return f"/aprendizaje/{curso_id}"


def enlace_reporte(curso_id: uuid.UUID) -> str:
    return f"/docente/cursos/{curso_id}/reporte"


def enlace_entregas(curso_id: uuid.UUID) -> str:
    return f"/docente/cursos/{curso_id}/entregas"


def _corto(texto: str, maximo: int) -> str:
    return texto if len(texto) <= maximo else f"{texto[: maximo - 1]}…"


def notificar(
    sesion_bd: Session,
    usuario_ids: Iterable[uuid.UUID],
    tipo: TipoNotificacion,
    titulo: str,
    mensaje: str = "",
    enlace: str | None = None,
    clave: str | None = None,
) -> int:
    """Crea el aviso para cada persona y lo guarda. Con `clave`, no repite avisos ya creados."""
    ids = list(dict.fromkeys(usuario_ids))
    if not ids:
        return 0
    try:
        if clave is not None:
            ya_avisados = set(
                sesion_bd.scalars(
                    select(Notificacion.usuario_id).where(
                        Notificacion.clave == clave, Notificacion.usuario_id.in_(ids)
                    )
                ).all()
            )
            ids = [usuario_id for usuario_id in ids if usuario_id not in ya_avisados]
        for usuario_id in ids:
            sesion_bd.add(
                Notificacion(
                    usuario_id=usuario_id,
                    tipo=tipo,
                    titulo=_corto(titulo, 150),
                    mensaje=_corto(mensaje, 300),
                    enlace=enlace,
                    clave=clave,
                )
            )
        sesion_bd.commit()
        return len(ids)
    except Exception:
        sesion_bd.rollback()
        logger.exception("No se pudieron crear las notificaciones tipo=%s", tipo.value)
        return 0


def docentes_del_curso(sesion_bd: Session, curso: Curso) -> list[uuid.UUID]:
    """Propietario y co-docentes activos que no son administradores."""
    co_docentes = sesion_bd.scalars(select(CoDocenteCurso.usuario_id).where(CoDocenteCurso.curso_id == curso.id)).all()
    ids = [curso.propietario_id, *co_docentes]
    return list(
        sesion_bd.scalars(
            select(Usuario.id).where(
                Usuario.id.in_(ids), Usuario.activo.is_(True), Usuario.rol != RolUsuario.ADMINISTRADOR
            )
        ).all()
    )


# --------------------------
# Avisos por evento
# --------------------------
def avisar_solicitud_docente(sesion_bd: Session, solicitante: Usuario) -> None:
    administradores = sesion_bd.scalars(
        select(Usuario.id).where(Usuario.rol == RolUsuario.ADMINISTRADOR, Usuario.activo.is_(True))
    ).all()
    notificar(
        sesion_bd,
        administradores,
        TipoNotificacion.SOLICITUD_DOCENTE,
        f"{solicitante.nombre_completo} quiere ser docente",
        "Revisa su solicitud para aprobarla o rechazarla.",
        ENLACE_SOLICITUDES,
    )


def avisar_curso_nuevo(sesion_bd: Session, curso: Curso) -> None:
    excluidos = set(docentes_del_curso(sesion_bd, curso)) | {curso.propietario_id}
    destinatarios = sesion_bd.scalars(
        select(Usuario.id).where(Usuario.activo.is_(True), Usuario.rol.in_(ROLES_POR_AUDIENCIA[curso.audiencia]))
    ).all()
    notificar(
        sesion_bd,
        [usuario_id for usuario_id in destinatarios if usuario_id not in excluidos],
        TipoNotificacion.CURSO_NUEVO,
        f"Nuevo curso: {curso.titulo}",
        curso.resumen or "Ya está disponible en el catálogo.",
        enlace_catalogo(curso.id),
        clave=f"curso_nuevo:{curso.id}",
    )


def _inscritos(sesion_bd: Session, curso_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        sesion_bd.scalars(
            select(Inscripcion.usuario_id)
            .join(Usuario, Usuario.id == Inscripcion.usuario_id)
            .where(Inscripcion.curso_id == curso_id, Usuario.activo.is_(True))
        ).all()
    )


def avisar_contenido_nuevo(sesion_bd: Session, curso: Curso, titulo_elemento: str) -> None:
    """Un aviso por día y curso, aunque el docente agregue varias lecciones."""
    notificar(
        sesion_bd,
        _inscritos(sesion_bd, curso.id),
        TipoNotificacion.CURSO_ACTUALIZADO,
        f"Contenido nuevo en {curso.titulo}",
        f"Se agregó «{titulo_elemento}».",
        enlace_aula(curso.id),
        clave=f"curso_actualizado:{curso.id}:{ahora_utc().date().isoformat()}",
    )


def avisar_inscritos(sesion_bd: Session, curso: Curso) -> None:
    total = sesion_bd.scalar(select(func.count(Inscripcion.id)).where(Inscripcion.curso_id == curso.id)) or 0
    superados = [umbral for umbral in UMBRALES_INSCRITOS if total > umbral]
    if not superados:
        return
    umbral = superados[-1]
    notificar(
        sesion_bd,
        docentes_del_curso(sesion_bd, curso),
        TipoNotificacion.INSCRITOS_CURSO,
        f"Más de {umbral} estudiantes en {curso.titulo}",
        f"Ya hay {total} personas haciendo tu curso.",
        enlace_reporte(curso.id),
        clave=f"inscritos:{curso.id}:{umbral}",
    )


def avisar_curso_aprobado(sesion_bd: Session, curso: Curso, estudiante: Usuario, inscripcion_id: uuid.UUID) -> None:
    notificar(
        sesion_bd,
        docentes_del_curso(sesion_bd, curso),
        TipoNotificacion.ESTUDIANTE_APROBO,
        f"{estudiante.nombre_completo} aprobó {curso.titulo}",
        "Completó todo el contenido del curso.",
        enlace_reporte(curso.id),
        clave=f"aprobo:{inscripcion_id}",
    )


def avisar_cuestionario_reprobado(
    sesion_bd: Session, curso: Curso, estudiante: Usuario, titulo_cuestionario: str, puntaje: int, clave: str
) -> None:
    notificar(
        sesion_bd,
        docentes_del_curso(sesion_bd, curso),
        TipoNotificacion.ESTUDIANTE_REPROBO,
        f"{estudiante.nombre_completo} no aprobó «{titulo_cuestionario}»",
        f"Obtuvo {puntaje}% en {curso.titulo}.",
        enlace_reporte(curso.id),
        clave=clave,
    )


def avisar_entrega(sesion_bd: Session, curso: Curso, estudiante: Usuario, titulo_examen: str) -> None:
    notificar(
        sesion_bd,
        docentes_del_curso(sesion_bd, curso),
        TipoNotificacion.ENTREGA_POR_REVISAR,
        f"{estudiante.nombre_completo} entregó «{titulo_examen}»",
        f"Revisa la entrega en {curso.titulo}.",
        enlace_entregas(curso.id),
    )


def avisar_revision(
    sesion_bd: Session, curso: Curso, estudiante_id: uuid.UUID, titulo_examen: str, aprobada: bool
) -> None:
    notificar(
        sesion_bd,
        [estudiante_id],
        TipoNotificacion.ENTREGA_REVISADA,
        f"Tu entrega de «{titulo_examen}» fue {'aprobada' if aprobada else 'desaprobada'}",
        "¡Bien hecho!" if aprobada else "Lee el comentario del docente y vuelve a entregar.",
        enlace_aula(curso.id),
    )


def _generar_recordatorios(sesion_bd: Session, usuario: Usuario) -> None:
    """Recordatorio semanal de cada curso sin terminar y sin actividad reciente."""
    from controllers.aprendizaje.servicio_aprendizaje import listar_mis_inscripciones

    if usuario.rol == RolUsuario.ADMINISTRADOR:
        return
    limite = ahora_utc() - timedelta(days=DIAS_PARA_RECORDATORIO)
    semana = "{}-{:02d}".format(*ahora_utc().isocalendar()[:2])
    for inscripcion in listar_mis_inscripciones(sesion_bd, usuario):
        ultima = inscripcion.ultima_actividad
        if ultima.tzinfo is None:
            ultima = ultima.replace(tzinfo=limite.tzinfo)
        if inscripcion.progreso.completado or ultima > limite:
            continue
        notificar(
            sesion_bd,
            [usuario.id],
            TipoNotificacion.RECORDATORIO_CURSO,
            f"Continúa {inscripcion.curso.titulo}",
            f"Llevas {inscripcion.progreso.porcentaje}% del curso. ¡Retómalo donde lo dejaste!",
            enlace_aula(inscripcion.curso.id),
            clave=f"recordatorio:{inscripcion.curso.id}:{semana}",
        )


# --------------------------
# Bandeja
# --------------------------
def listar_notificaciones(sesion_bd: Session, usuario: Usuario, limite: int) -> ListaNotificaciones:
    _generar_recordatorios(sesion_bd, usuario)
    elementos = sesion_bd.scalars(
        select(Notificacion)
        .where(Notificacion.usuario_id == usuario.id)
        .order_by(Notificacion.fecha_creacion.desc())
        .limit(limite)
    ).all()
    no_leidas = sesion_bd.scalar(
        select(func.count(Notificacion.id)).where(
            Notificacion.usuario_id == usuario.id, Notificacion.leida_en.is_(None)
        )
    )
    return ListaNotificaciones(
        no_leidas=no_leidas or 0, elementos=[NotificacionRespuesta.model_validate(n) for n in elementos]
    )


def marcar_leida(sesion_bd: Session, usuario: Usuario, notificacion_id: uuid.UUID) -> None:
    sesion_bd.execute(
        update(Notificacion)
        .where(
            Notificacion.id == notificacion_id,
            Notificacion.usuario_id == usuario.id,
            Notificacion.leida_en.is_(None),
        )
        .values(leida_en=ahora_utc())
    )
    sesion_bd.commit()


def marcar_todas_leidas(sesion_bd: Session, usuario: Usuario) -> None:
    sesion_bd.execute(
        update(Notificacion)
        .where(Notificacion.usuario_id == usuario.id, Notificacion.leida_en.is_(None))
        .values(leida_en=ahora_utc())
    )
    sesion_bd.commit()
