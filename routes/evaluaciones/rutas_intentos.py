"""Cuestionarios en el aula: el estudiante los responde y recibe su nota al instante."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.evaluaciones.servicio_intentos import consultar_cuestionario, presentar_intento
from database.database import get_db
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.evaluaciones.esquemas_evaluaciones import (
    CuestionarioEstudiante,
    RespuestaIntentoCuestionario,
    SolicitudIntento,
)

router = APIRouter()


@router.get(
    "/cursos/{curso_id}/lecciones/{leccion_id}/cuestionario",
    response_model=CuestionarioEstudiante,
    summary="Ver el cuestionario de una lección",
    description="Sin las respuestas correctas. Incluye mis intentos y la corrección del último.",
    operation_id="consultar_cuestionario_estudiante",
    responses=respuestas_error(401, 403, 404, 409),
)
def ruta_consultar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return consultar_cuestionario(sesion_bd, usuario, curso_id, leccion_id)


@router.post(
    "/cursos/{curso_id}/lecciones/{leccion_id}/cuestionario/intentos",
    response_model=RespuestaIntentoCuestionario,
    status_code=status.HTTP_201_CREATED,
    summary="Presentar el cuestionario",
    description=(
        "Se califica al instante: porcentaje de preguntas acertadas. Al aprobar, la lección queda "
        "completada. 409 `SIN_INTENTOS` si ya no quedan intentos."
    ),
    operation_id="presentar_cuestionario",
    responses=respuestas_error(401, 403, 404, 409, 422),
)
def ruta_presentar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    datos: SolicitudIntento,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return presentar_intento(sesion_bd, usuario, curso_id, leccion_id, datos)
