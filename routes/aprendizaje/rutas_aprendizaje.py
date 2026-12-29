"""Aprendizaje: inscribirse en cursos, ver el aula, marcar el avance y obtener el certificado."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status
from sqlalchemy.orm import Session

from controllers.aprendizaje.servicio_aprendizaje import (
    cancelar_inscripcion,
    consultar_aula,
    inscribirse,
    listar_mis_inscripciones,
    marcar_leccion,
)
from controllers.aprendizaje.servicio_certificados import listar_mis_certificados, obtener_certificado
from controllers.correo.servicio_correo import enviar_correo
from database.database import get_db
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.aprendizaje.esquemas_aprendizaje import CursoAula, InscripcionResumen
from schemas.certificados.esquemas_certificados import CertificadoRespuesta
from schemas.errores.respuestas_openapi import respuestas_error

router = APIRouter()


@router.get(
    "",
    response_model=list[InscripcionResumen],
    summary="Listar mis inscripciones",
    description="Cursos publicados en los que estoy inscrito, con su progreso. Los más recientes primero.",
    operation_id="listar_mis_inscripciones",
    responses=respuestas_error(401),
)
def ruta_listar(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    return listar_mis_inscripciones(sesion_bd, usuario)


@router.post(
    "/cursos/{curso_id}",
    response_model=CursoAula,
    status_code=status.HTTP_201_CREATED,
    summary="Inscribirme en un curso",
    description=(
        "El curso debe estar publicado y su audiencia incluir mi rol. "
        "Si ya estoy inscrito, devuelve el aula sin duplicar la inscripción."
    ),
    operation_id="inscribirse_curso",
    responses=respuestas_error(401, 404, 409),
)
def ruta_inscribirse(
    curso_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    return inscribirse(sesion_bd, usuario, curso_id)


@router.get(
    "/cursos/{curso_id}",
    response_model=CursoAula,
    summary="Ver el aula del curso",
    description="Lecciones con su contenido y mi progreso. En modo secuencial, las lecciones bloqueadas solo traen el título.",
    operation_id="consultar_aula",
    responses=respuestas_error(401, 403, 404),
)
def ruta_aula(
    curso_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    return consultar_aula(sesion_bd, usuario, curso_id)


@router.delete(
    "/cursos/{curso_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cancelar mi inscripción",
    description="Me retira del curso y borra mi progreso.",
    operation_id="cancelar_inscripcion",
    responses=respuestas_error(401, 403),
)
def ruta_cancelar(
    curso_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    cancelar_inscripcion(sesion_bd, usuario, curso_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/cursos/{curso_id}/lecciones/{leccion_id}/completada",
    response_model=CursoAula,
    summary="Marcar una lección como completada",
    description=(
        "En modo secuencial solo se puede completar una lección cuyas anteriores ya estén completadas. "
        "Una lección con cuestionario se completa sola al aprobarlo (409 `CUESTIONARIO_PENDIENTE` si no)."
    ),
    operation_id="completar_leccion",
    responses=respuestas_error(401, 403, 404, 409),
)
def ruta_completar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return marcar_leccion(sesion_bd, usuario, curso_id, leccion_id, completada=True)


@router.delete(
    "/cursos/{curso_id}/lecciones/{leccion_id}/completada",
    response_model=CursoAula,
    summary="Desmarcar una lección",
    description="Vuelve a dejar la lección como pendiente.",
    operation_id="desmarcar_leccion",
    responses=respuestas_error(401, 403, 404),
)
def ruta_desmarcar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return marcar_leccion(sesion_bd, usuario, curso_id, leccion_id, completada=False)


@router.post(
    "/cursos/{curso_id}/certificado",
    response_model=CertificadoRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Obtener mi certificado del curso",
    description=(
        "Se emite al completar todas las lecciones (las que tienen cuestionario, aprobándolo). "
        "Si ya existe, lo devuelve con 200. El primero llega también por correo."
    ),
    operation_id="obtener_certificado",
    responses={**respuestas_error(401, 403, 404, 409), 200: {"model": CertificadoRespuesta, "description": "Ya existía."}},
)
def ruta_obtener_certificado(
    curso_id: uuid.UUID,
    respuesta: Response,
    tareas: BackgroundTasks,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    certificado, nuevo, aviso = obtener_certificado(sesion_bd, usuario, curso_id)
    if not nuevo:
        respuesta.status_code = status.HTTP_200_OK
    if aviso is not None:
        tareas.add_task(enviar_correo, aviso)
    return certificado


@router.get(
    "/certificados",
    response_model=list[CertificadoRespuesta],
    summary="Listar mis certificados",
    operation_id="listar_mis_certificados",
    responses=respuestas_error(401),
)
def ruta_mis_certificados(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    return listar_mis_certificados(sesion_bd, usuario)
