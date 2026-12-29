"""Endpoint público de salud, usado por el frontend y por el despliegue."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from controllers.sistema.servicio_salud import consultar_salud
from database.database import get_db
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.sistema.esquemas_salud import RespuestaSalud

router = APIRouter()


@router.get(
    "/salud",
    response_model=RespuestaSalud,
    summary="Consultar el estado del servicio",
    description="Responde `ok` cuando el API y la base de datos PostgreSQL están disponibles.",
    operation_id="consultar_salud",
    responses=respuestas_error(500, 503),
)
def ruta_consultar_salud(sesion: Session = Depends(get_db)) -> dict:
    """Delega la verificación al servicio de salud."""
    return consultar_salud(sesion)
