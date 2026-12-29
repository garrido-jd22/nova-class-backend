"""Catálogo de cursos publicados, filtrado por la audiencia que corresponde al rol."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from controllers.cursos.servicio_catalogo import consultar_curso_catalogo, listar_catalogo
from database.database import get_db
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.cursos.esquemas_cursos import CursoCatalogoDetalle, RespuestaListaCatalogo
from schemas.errores.respuestas_openapi import respuestas_error

router = APIRouter()


@router.get(
    "",
    response_model=RespuestaListaCatalogo,
    summary="Listar cursos del catálogo",
    description="Estudiantes ven cursos para estudiantes o para todos; docentes, cursos para docentes o para todos.",
    operation_id="listar_catalogo",
    responses=respuestas_error(401, 403),
)
def ruta_listar(
    busqueda: str | None = Query(default=None, max_length=100),
    pagina: int = Query(default=1, ge=1),
    tamano_pagina: int = Query(default=12, ge=1, le=50),
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return listar_catalogo(sesion_bd, usuario, busqueda, pagina, tamano_pagina)


@router.get(
    "/{curso_id}",
    response_model=CursoCatalogoDetalle,
    summary="Consultar un curso del catálogo",
    description="Presentación y temario del curso publicado.",
    operation_id="consultar_curso_catalogo",
    responses=respuestas_error(401, 403, 404),
)
def ruta_consultar(
    curso_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    return consultar_curso_catalogo(sesion_bd, usuario, curso_id)
