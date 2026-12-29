"""Comunidad: comentarios, preguntas y respuestas en cada lección."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.comunidad.servicio_comunidad import (
    destacar_respuesta,
    editar_mensaje,
    eliminar_mensaje,
    listar_mensajes,
    listar_preguntas_pendientes,
    publicar_mensaje,
    responder_mensaje,
)
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.comunidad.esquemas_comunidad import (
    ConversacionLeccion,
    MensajeRespuesta,
    PreguntasPendientes,
    SolicitudDestacar,
    SolicitudEditarMensaje,
    SolicitudMensaje,
    SolicitudRespuesta,
)
from schemas.errores.respuestas_openapi import respuestas_error

router = APIRouter()
ERRORES = respuestas_error(401, 403, 404)
PARTICIPAN = (
    "Participan quienes están inscritos en el curso publicado, sus docentes y el administrador."
)


@router.get(
    "/preguntas-pendientes",
    response_model=PreguntasPendientes,
    summary="Preguntas sin responder de mis cursos",
    description=(
        "Preguntas de los cursos que enseño (propietario o co-docente) que aún no tienen una respuesta "
        "destacada ni una respuesta de un docente del curso."
    ),
    operation_id="listar_preguntas_pendientes",
    responses=respuestas_error(401, 403),
)
def ruta_pendientes(usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)):
    return listar_preguntas_pendientes(sesion_bd, usuario)


@router.get(
    "/cursos/{curso_id}/lecciones/{leccion_id}/mensajes",
    response_model=ConversacionLeccion,
    summary="Ver la conversación de una lección",
    description=f"Comentarios y preguntas, los más recientes primero, con sus respuestas. {PARTICIPAN}",
    operation_id="listar_mensajes_leccion",
    responses=ERRORES,
)
def ruta_listar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return listar_mensajes(sesion_bd, usuario, curso_id, leccion_id)


@router.post(
    "/cursos/{curso_id}/lecciones/{leccion_id}/mensajes",
    response_model=MensajeRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Comentar o preguntar en una lección",
    description=PARTICIPAN,
    operation_id="publicar_mensaje_leccion",
    responses={**ERRORES, **respuestas_error(422)},
)
def ruta_publicar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    datos: SolicitudMensaje,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return publicar_mensaje(sesion_bd, usuario, curso_id, leccion_id, datos)


@router.post(
    "/mensajes/{mensaje_id}/respuestas",
    response_model=MensajeRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Responder un mensaje",
    description="Devuelve el mensaje raíz con todas sus respuestas. Las respuestas tienen un solo nivel.",
    operation_id="responder_mensaje",
    responses={**ERRORES, **respuestas_error(422)},
)
def ruta_responder(
    mensaje_id: uuid.UUID,
    datos: SolicitudRespuesta,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return responder_mensaje(sesion_bd, usuario, mensaje_id, datos.contenido)


@router.put(
    "/mensajes/{mensaje_id}",
    response_model=MensajeRespuesta,
    summary="Editar mi mensaje",
    description="Solo el autor. Devuelve el mensaje raíz con sus respuestas.",
    operation_id="editar_mensaje",
    responses={**ERRORES, **respuestas_error(422)},
)
def ruta_editar(
    mensaje_id: uuid.UUID,
    datos: SolicitudEditarMensaje,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return editar_mensaje(sesion_bd, usuario, mensaje_id, datos.contenido)


@router.delete(
    "/mensajes/{mensaje_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Borrar un mensaje",
    description="El autor, un docente del curso o el administrador. Borrar un mensaje raíz borra sus respuestas.",
    operation_id="eliminar_mensaje",
    responses=ERRORES,
)
def ruta_eliminar(
    mensaje_id: uuid.UUID,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    eliminar_mensaje(sesion_bd, usuario, mensaje_id)


@router.put(
    "/mensajes/{mensaje_id}/destacada",
    response_model=MensajeRespuesta,
    summary="Destacar la respuesta correcta de una pregunta",
    description=(
        "Un docente del curso o quien hizo la pregunta. Solo hay una destacada por pregunta: "
        "destacar otra quita la anterior."
    ),
    operation_id="destacar_respuesta",
    responses={**ERRORES, **respuestas_error(409)},
)
def ruta_destacar(
    mensaje_id: uuid.UUID,
    datos: SolicitudDestacar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return destacar_respuesta(sesion_bd, usuario, mensaje_id, datos.destacada)
