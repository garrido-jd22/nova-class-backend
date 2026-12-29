"""Verificación pública de certificados: no requiere sesión."""

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from controllers.aprendizaje.servicio_certificados import verificar_certificado
from database.database import get_db
from schemas.certificados.esquemas_certificados import CertificadoRespuesta
from schemas.errores.respuestas_openapi import respuestas_error

router = APIRouter()


@router.get(
    "/{codigo}",
    response_model=CertificadoRespuesta,
    summary="Verificar un certificado",
    description="Cualquiera con el código puede comprobar que el certificado es auténtico.",
    operation_id="verificar_certificado",
    responses=respuestas_error(404),
)
def ruta_verificar(
    codigo: str = Path(max_length=20, examples=["NC-7KQ2-M9XD"]),
    sesion_bd: Session = Depends(get_db),
):
    return verificar_certificado(sesion_bd, codigo)
