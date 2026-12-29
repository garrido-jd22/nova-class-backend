"""Constructor de cursos: módulos y lecciones. Cada operación devuelve el curso actualizado."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.cursos.servicio_contenido_curso import (
    actualizar_leccion,
    actualizar_modulo,
    crear_leccion,
    crear_modulo,
    eliminar_leccion,
    eliminar_modulo,
    ordenar_lecciones,
    ordenar_modulos,
)
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from models.autenticacion.usuario import Usuario
from schemas.cursos.esquemas_cursos import (
    CursoDetalle,
    SolicitudActualizarLeccion,
    SolicitudActualizarModulo,
    SolicitudLeccion,
    SolicitudModulo,
    SolicitudOrden,
)
from schemas.errores.respuestas_openapi import respuestas_error

router = APIRouter()
ERRORES = respuestas_error(401, 403, 404, 422)


@router.post(
    "/{curso_id}/modulos",
    response_model=CursoDetalle,
    status_code=status.HTTP_201_CREATED,
    summary="Agregar un módulo",
    description="Se agrega al final del curso.",
    operation_id="crear_modulo",
    responses=ERRORES,
)
def ruta_crear_modulo(
    curso_id: uuid.UUID,
    datos: SolicitudModulo,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return crear_modulo(sesion_bd, usuario, curso_id, datos)


@router.put(
    "/{curso_id}/modulos/orden",
    response_model=CursoDetalle,
    summary="Reordenar los módulos",
    operation_id="ordenar_modulos",
    responses=ERRORES,
)
def ruta_ordenar_modulos(
    curso_id: uuid.UUID,
    datos: SolicitudOrden,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return ordenar_modulos(sesion_bd, usuario, curso_id, datos.ids)


@router.patch(
    "/{curso_id}/modulos/{modulo_id}",
    response_model=CursoDetalle,
    summary="Editar un módulo",
    operation_id="actualizar_modulo",
    responses=ERRORES,
)
def ruta_actualizar_modulo(
    curso_id: uuid.UUID,
    modulo_id: uuid.UUID,
    datos: SolicitudActualizarModulo,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return actualizar_modulo(sesion_bd, usuario, curso_id, modulo_id, datos)


@router.delete(
    "/{curso_id}/modulos/{modulo_id}",
    response_model=CursoDetalle,
    summary="Eliminar un módulo",
    description="Borra también sus lecciones.",
    operation_id="eliminar_modulo",
    responses=ERRORES,
)
def ruta_eliminar_modulo(
    curso_id: uuid.UUID,
    modulo_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return eliminar_modulo(sesion_bd, usuario, curso_id, modulo_id)


@router.post(
    "/{curso_id}/modulos/{modulo_id}/lecciones",
    response_model=CursoDetalle,
    status_code=status.HTTP_201_CREATED,
    summary="Agregar una lección",
    description="Texto, video de YouTube opcional y enlaces a materiales. Se agrega al final del módulo.",
    operation_id="crear_leccion",
    responses=ERRORES,
)
def ruta_crear_leccion(
    curso_id: uuid.UUID,
    modulo_id: uuid.UUID,
    datos: SolicitudLeccion,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return crear_leccion(sesion_bd, usuario, curso_id, modulo_id, datos)


@router.put(
    "/{curso_id}/modulos/{modulo_id}/lecciones/orden",
    response_model=CursoDetalle,
    summary="Reordenar las lecciones de un módulo",
    operation_id="ordenar_lecciones",
    responses=ERRORES,
)
def ruta_ordenar_lecciones(
    curso_id: uuid.UUID,
    modulo_id: uuid.UUID,
    datos: SolicitudOrden,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return ordenar_lecciones(sesion_bd, usuario, curso_id, modulo_id, datos.ids)


@router.patch(
    "/{curso_id}/lecciones/{leccion_id}",
    response_model=CursoDetalle,
    summary="Editar una lección",
    description="Solo se aplican los campos enviados. `url_video: null` quita el video; `recursos` reemplaza la lista.",
    operation_id="actualizar_leccion",
    responses=ERRORES,
)
def ruta_actualizar_leccion(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    datos: SolicitudActualizarLeccion,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return actualizar_leccion(sesion_bd, usuario, curso_id, leccion_id, datos)


@router.delete(
    "/{curso_id}/lecciones/{leccion_id}",
    response_model=CursoDetalle,
    summary="Eliminar una lección",
    operation_id="eliminar_leccion",
    responses=ERRORES,
)
def ruta_eliminar_leccion(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return eliminar_leccion(sesion_bd, usuario, curso_id, leccion_id)
