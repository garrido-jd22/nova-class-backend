"""Materiales PDF y videos de una lección: subida directa al almacenamiento y URLs para verlos."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.cursos.servicio_archivos_leccion import (
    confirmar_subida,
    eliminar_archivo,
    pedir_subida,
    url_para_ver,
)
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.cursos.esquemas_cursos import CursoDetalle, SolicitudSubidaArchivo, SubidaArchivo, UrlArchivo
from schemas.errores.respuestas_openapi import respuestas_error

router_docente = APIRouter()
router_ver = APIRouter()
ERRORES = respuestas_error(401, 403, 404, 409, 413, 422)


@router_docente.post(
    "/{curso_id}/lecciones/{leccion_id}/archivos",
    response_model=SubidaArchivo,
    status_code=status.HTTP_201_CREATED,
    summary="Pedir la subida de un material PDF o un video",
    description=(
        "Valida formato y tamaño (`MEGAS_MAXIMOS_MATERIAL`, `MEGAS_MAXIMOS_VIDEO`) y devuelve una URL firmada. "
        "El navegador sube el archivo con **PUT** a esa URL, enviando las `cabeceras` indicadas, y luego llama a "
        "*Confirmar la subida*. En producción la URL es de Cloudflare R2: el archivo no pasa por el backend."
    ),
    operation_id="pedir_subida_archivo_leccion",
    responses=ERRORES,
)
def ruta_pedir_subida(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    datos: SolicitudSubidaArchivo,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return pedir_subida(sesion_bd, usuario, curso_id, leccion_id, datos)


@router_docente.post(
    "/{curso_id}/lecciones/{leccion_id}/archivos/{archivo_id}/confirmar",
    response_model=CursoDetalle,
    summary="Confirmar la subida",
    description="Revisa que el archivo llegó completo y que es del tipo declarado. Si no, lo borra.",
    operation_id="confirmar_subida_archivo_leccion",
    responses=ERRORES,
)
def ruta_confirmar_subida(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    archivo_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return confirmar_subida(sesion_bd, usuario, curso_id, leccion_id, archivo_id)


@router_docente.delete(
    "/{curso_id}/lecciones/{leccion_id}/archivos/{archivo_id}",
    response_model=CursoDetalle,
    summary="Eliminar un material o video",
    operation_id="eliminar_archivo_leccion",
    responses=ERRORES,
)
def ruta_eliminar_archivo(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    archivo_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return eliminar_archivo(sesion_bd, usuario, curso_id, leccion_id, archivo_id)


@router_ver.get(
    "/{archivo_id}/url",
    response_model=UrlArchivo,
    summary="URL temporal para ver un material o video",
    description=(
        "Para los inscritos en el curso, sus docentes y los administradores. La URL vence "
        "(`MINUTOS_URL_FIRMADA`) y abre el archivo `inline`, para mostrarlo dentro de NovaClass."
    ),
    operation_id="url_archivo_leccion",
    responses=respuestas_error(401, 404),
)
def ruta_url_archivo(
    archivo_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    return url_para_ver(sesion_bd, usuario, archivo_id)
