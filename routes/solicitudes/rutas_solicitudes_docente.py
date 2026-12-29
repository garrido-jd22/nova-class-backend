"""Revisión de solicitudes para ser docente. Exclusivo del administrador."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from controllers.correo.servicio_correo import enviar_correo
from controllers.solicitudes.servicio_solicitudes_docente import listar_solicitudes, resolver_solicitud
from database.database import get_db
from dependencies.acceso_por_rol import requerir_administrador
from models.autenticacion.usuario import Usuario
from models.usuarios.solicitud_docente import EstadoSolicitud
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.solicitudes.esquemas_solicitudes import (
    RespuestaListaSolicitudes,
    SolicitudDocenteAdminRespuesta,
    SolicitudResolverSolicitudDocente,
)

router = APIRouter(dependencies=[Depends(requerir_administrador)])


@router.get(
    "",
    response_model=RespuestaListaSolicitudes,
    summary="Listar solicitudes para ser docente",
    description="Lista paginada; filtra por estado (por defecto, todas).",
    operation_id="listar_solicitudes_docente",
    responses=respuestas_error(401, 403),
)
def ruta_listar(
    estado: EstadoSolicitud | None = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    tamano_pagina: int = Query(default=20, ge=1, le=100),
    sesion_bd: Session = Depends(get_db),
):
    return listar_solicitudes(sesion_bd, estado, pagina, tamano_pagina)


def _resolver(
    solicitud_id: uuid.UUID,
    aprobar: bool,
    datos: SolicitudResolverSolicitudDocente,
    tareas: BackgroundTasks,
    administrador: Usuario,
    sesion_bd: Session,
):
    solicitud, aviso = resolver_solicitud(sesion_bd, administrador, solicitud_id, aprobar, datos.respuesta)
    tareas.add_task(enviar_correo, aviso)
    return solicitud


@router.post(
    "/{solicitud_id}/aprobar",
    response_model=SolicitudDocenteAdminRespuesta,
    summary="Aprobar una solicitud",
    description="Cambia el rol del usuario a **docente** y le avisa por correo.",
    operation_id="aprobar_solicitud_docente",
    responses=respuestas_error(401, 403, 404, 409, 422),
)
def ruta_aprobar(
    solicitud_id: uuid.UUID,
    tareas: BackgroundTasks,
    datos: SolicitudResolverSolicitudDocente | None = None,
    administrador: Usuario = Depends(requerir_administrador),
    sesion_bd: Session = Depends(get_db),
):
    return _resolver(
        solicitud_id, True, datos or SolicitudResolverSolicitudDocente(), tareas, administrador, sesion_bd
    )


@router.post(
    "/{solicitud_id}/rechazar",
    response_model=SolicitudDocenteAdminRespuesta,
    summary="Rechazar una solicitud",
    description="El usuario sigue como estudiante y recibe un correo con el comentario, si lo hay.",
    operation_id="rechazar_solicitud_docente",
    responses=respuestas_error(401, 403, 404, 409, 422),
)
def ruta_rechazar(
    solicitud_id: uuid.UUID,
    tareas: BackgroundTasks,
    datos: SolicitudResolverSolicitudDocente | None = None,
    administrador: Usuario = Depends(requerir_administrador),
    sesion_bd: Session = Depends(get_db),
):
    return _resolver(
        solicitud_id, False, datos or SolicitudResolverSolicitudDocente(), tareas, administrador, sesion_bd
    )
