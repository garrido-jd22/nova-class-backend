"""Apariencia de la plataforma: pública para leer, del administrador para editar."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from controllers.plataforma.servicio_configuracion import actualizar_configuracion, consultar_configuracion
from database.database import get_db
from dependencies.acceso_por_rol import requerir_administrador
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.plataforma.esquemas_plataforma import ConfiguracionRespuesta, SolicitudConfiguracion

router = APIRouter()


@router.get(
    "",
    response_model=ConfiguracionRespuesta,
    summary="Consultar la apariencia",
    description="Color principal de la plataforma. Es pública: la usa el frontend en todas las páginas.",
    operation_id="consultar_configuracion",
)
def ruta_consultar(sesion_bd: Session = Depends(get_db)):
    return consultar_configuracion(sesion_bd)


@router.put(
    "",
    response_model=ConfiguracionRespuesta,
    summary="Editar la apariencia",
    description="Cambia el color principal de toda la plataforma. Solo para administradores.",
    operation_id="editar_configuracion",
    responses=respuestas_error(401, 403, 422),
)
def ruta_editar(
    datos: SolicitudConfiguracion,
    administrador: Usuario = Depends(requerir_administrador),
    sesion_bd: Session = Depends(get_db),
):
    return actualizar_configuracion(sesion_bd, administrador, datos)
