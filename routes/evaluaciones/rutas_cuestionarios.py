"""Cuestionarios del constructor: el docente los crea por lección y consulta los resultados."""

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from controllers.evaluaciones.servicio_cuestionarios import (
    consultar_cuestionario,
    consultar_resultados,
    eliminar_cuestionario,
    guardar_cuestionario,
)
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.evaluaciones.esquemas_evaluaciones import (
    CuestionarioDocente,
    ResultadosCuestionario,
    SolicitudCuestionario,
)

router = APIRouter()
ERRORES = respuestas_error(401, 403, 404)


@router.get(
    "/{curso_id}/lecciones/{leccion_id}/cuestionario",
    response_model=CuestionarioDocente,
    summary="Ver el cuestionario de una lección",
    description="Incluye las respuestas correctas. Solo para quien puede editar el curso.",
    operation_id="consultar_cuestionario_docente",
    responses=ERRORES,
)
def ruta_consultar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return consultar_cuestionario(sesion_bd, usuario, curso_id, leccion_id)


@router.put(
    "/{curso_id}/lecciones/{leccion_id}/cuestionario",
    response_model=CuestionarioDocente,
    summary="Crear o reemplazar el cuestionario de una lección",
    description=(
        "Envía el cuestionario completo. Las preguntas se reemplazan; los intentos ya presentados "
        "conservan su nota. Opción única y verdadero/falso llevan una sola opción correcta. "
        "Responde 201 si lo crea y 200 si lo reemplaza."
    ),
    operation_id="guardar_cuestionario",
    responses={**ERRORES, **respuestas_error(422), 201: {"model": CuestionarioDocente, "description": "Creado."}},
)
def ruta_guardar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    datos: SolicitudCuestionario,
    respuesta: Response,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    cuestionario, creado = guardar_cuestionario(sesion_bd, usuario, curso_id, leccion_id, datos)
    if creado:
        respuesta.status_code = status.HTTP_201_CREATED
    return cuestionario


@router.delete(
    "/{curso_id}/lecciones/{leccion_id}/cuestionario",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Quitar el cuestionario de una lección",
    description="Borra también los intentos de los estudiantes.",
    operation_id="eliminar_cuestionario",
    responses=ERRORES,
)
def ruta_eliminar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    eliminar_cuestionario(sesion_bd, usuario, curso_id, leccion_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{curso_id}/lecciones/{leccion_id}/cuestionario/resultados",
    response_model=ResultadosCuestionario,
    summary="Resultados del cuestionario",
    description="Mejor nota, intentos y si aprobó, por cada estudiante que lo presentó.",
    operation_id="consultar_resultados_cuestionario",
    responses=ERRORES,
)
def ruta_resultados(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return consultar_resultados(sesion_bd, usuario, curso_id, leccion_id)
