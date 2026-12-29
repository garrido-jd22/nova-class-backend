"""Reportes de curso para sus docentes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from controllers.reportes.servicio_reportes import consultar_reporte
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.reportes.esquemas_reportes import ReporteCurso

router = APIRouter()


@router.get(
    "/{curso_id}/reporte",
    response_model=ReporteCurso,
    summary="Reporte del curso",
    description=(
        "Resumen de inscritos y avance, porcentaje de estudiantes que completó cada lección, resultados de "
        "cada cuestionario con el acierto por pregunta, y la lista de estudiantes. Alertas tempranas: "
        "estudiantes sin actividad hace 14 días o más (`inactivo`) y preguntas donde la mayoría falla "
        "(`dificil`). Para quien puede editar el curso."
    ),
    operation_id="consultar_reporte_curso",
    responses=respuestas_error(401, 403, 404),
)
def ruta_reporte(curso_id: uuid.UUID, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)):
    return consultar_reporte(sesion_bd, usuario, curso_id)
