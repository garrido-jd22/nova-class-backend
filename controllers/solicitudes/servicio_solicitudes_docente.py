"""Solicitudes de estudiantes para convertirse en docentes."""

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from controllers.notificaciones import servicio_notificaciones as notificaciones
from controllers.correo.mensajes_correo import correo_nueva_solicitud_docente, correo_solicitud_docente_resuelta
from controllers.correo.servicio_correo import MensajeCorreo
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_autenticacion import OperacionNoPermitida
from models.autenticacion.usuario import RolUsuario, Usuario
from models.usuarios.solicitud_docente import EstadoSolicitud, SolicitudDocente
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.solicitudes")

# Cuentas que toman cursos y pueden pedir ser docentes.
ROLES_SIN_CURSOS = (RolUsuario.ESTUDIANTE, RolUsuario.PADRE)


def obtener_ultima_solicitud(sesion_bd: Session, usuario: Usuario) -> SolicitudDocente | None:
    return sesion_bd.scalar(
        select(SolicitudDocente)
        .where(SolicitudDocente.usuario_id == usuario.id)
        .order_by(SolicitudDocente.fecha_creacion.desc())
        .limit(1)
    )


def crear_solicitud(sesion_bd: Session, usuario: Usuario, motivo: str) -> tuple[SolicitudDocente, list[MensajeCorreo]]:
    """Registra la solicitud y prepara el aviso para cada administrador activo."""
    if usuario.rol not in ROLES_SIN_CURSOS:
        raise OperacionNoPermitida("Tu cuenta ya tiene permisos para crear cursos.")
    ultima = obtener_ultima_solicitud(sesion_bd, usuario)
    if ultima is not None and ultima.estado == EstadoSolicitud.PENDIENTE:
        raise OperacionNoPermitida("Ya tienes una solicitud pendiente de revisión.")

    solicitud = SolicitudDocente(usuario_id=usuario.id, motivo=motivo.strip())
    sesion_bd.add(solicitud)
    sesion_bd.commit()
    logger.info("Solicitud docente creada solicitud_id=%s usuario_id=%s", solicitud.id, usuario.id)
    notificaciones.avisar_solicitud_docente(sesion_bd, usuario)

    administradores = sesion_bd.scalars(
        select(Usuario).where(Usuario.rol == RolUsuario.ADMINISTRADOR, Usuario.activo.is_(True))
    ).all()
    avisos = [
        correo_nueva_solicitud_docente(admin.correo, admin.nombres, usuario.nombre_completo) for admin in administradores
    ]
    return solicitud, avisos


def listar_solicitudes(
    sesion_bd: Session, estado: EstadoSolicitud | None, pagina: int, tamano_pagina: int
) -> dict:
    filtros = [SolicitudDocente.estado == estado] if estado else []
    total = sesion_bd.scalar(select(func.count()).select_from(SolicitudDocente).where(*filtros))
    elementos = sesion_bd.scalars(
        select(SolicitudDocente)
        .options(joinedload(SolicitudDocente.usuario))
        .where(*filtros)
        .order_by(SolicitudDocente.fecha_creacion.desc())
        .offset((pagina - 1) * tamano_pagina)
        .limit(tamano_pagina)
    ).all()
    return {"elementos": elementos, "total": total, "pagina": pagina, "tamano_pagina": tamano_pagina}


def resolver_solicitud(
    sesion_bd: Session, administrador: Usuario, solicitud_id: uuid.UUID, aprobar: bool, respuesta: str | None
) -> tuple[SolicitudDocente, MensajeCorreo]:
    """Aprueba (y cambia el rol a docente) o rechaza una solicitud pendiente."""
    solicitud = sesion_bd.get(SolicitudDocente, solicitud_id)
    if solicitud is None:
        raise RecursoNoEncontrado("solicitud")
    if solicitud.estado != EstadoSolicitud.PENDIENTE:
        raise OperacionNoPermitida("La solicitud ya fue resuelta.")

    solicitud.estado = EstadoSolicitud.APROBADA if aprobar else EstadoSolicitud.RECHAZADA
    solicitud.respuesta = respuesta.strip() if respuesta and respuesta.strip() else None
    solicitud.revisada_por_id = administrador.id
    solicitud.revisada_en = ahora_utc()
    usuario = solicitud.usuario
    if aprobar and usuario.rol in ROLES_SIN_CURSOS:
        usuario.rol = RolUsuario.DOCENTE
    sesion_bd.commit()
    logger.info(
        "Solicitud docente resuelta solicitud_id=%s estado=%s admin_id=%s",
        solicitud.id,
        solicitud.estado.value,
        administrador.id,
    )
    aviso = correo_solicitud_docente_resuelta(usuario.correo, usuario.nombres, aprobar, solicitud.respuesta)
    return solicitud, aviso
