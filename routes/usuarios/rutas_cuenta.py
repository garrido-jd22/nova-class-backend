"""Cuenta del usuario autenticado."""

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from controllers.correo.servicio_correo import enviar_correo
from controllers.solicitudes.servicio_solicitudes_docente import crear_solicitud, obtener_ultima_solicitud
from database.database import get_db
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.solicitudes.esquemas_solicitudes import SolicitudCrearSolicitudDocente, SolicitudDocenteRespuesta
from schemas.usuarios.esquemas_usuarios import UsuarioRespuesta

router = APIRouter()


@router.get(
    "/yo",
    response_model=UsuarioRespuesta,
    summary="Consultar mi cuenta",
    description="Devuelve los datos y el rol del usuario autenticado.",
    operation_id="consultar_mi_cuenta",
    responses=respuestas_error(401, 403),
)
def ruta_mi_cuenta(usuario: Usuario = Depends(obtener_usuario_actual)):
    return usuario


@router.get(
    "/solicitud-docente",
    response_model=SolicitudDocenteRespuesta | None,
    summary="Consultar mi solicitud para ser docente",
    description="Devuelve la solicitud más reciente o `null` si nunca ha enviado una.",
    operation_id="consultar_mi_solicitud_docente",
    responses=respuestas_error(401, 403),
)
def ruta_mi_solicitud(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    return obtener_ultima_solicitud(sesion_bd, usuario)


@router.post(
    "/solicitud-docente",
    response_model=SolicitudDocenteRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Solicitar el rol de docente",
    description="Solo estudiantes, con una solicitud pendiente a la vez. Se avisa por correo a los administradores.",
    operation_id="solicitar_rol_docente",
    responses=respuestas_error(401, 403, 409, 422),
)
def ruta_solicitar_docente(
    datos: SolicitudCrearSolicitudDocente,
    tareas: BackgroundTasks,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    solicitud, avisos = crear_solicitud(sesion_bd, usuario, datos.motivo)
    for aviso in avisos:
        tareas.add_task(enviar_correo, aviso)
    return solicitud
