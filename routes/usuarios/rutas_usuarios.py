"""Gestión de usuarios. Exclusivo del administrador."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from controllers.usuarios.servicio_usuarios import actualizar_usuario, crear_usuario, listar_usuarios, obtener_usuario
from database.database import get_db
from dependencies.acceso_por_rol import requerir_administrador
from models.autenticacion.usuario import RolUsuario, Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.usuarios.esquemas_usuarios import (
    RespuestaListaUsuarios,
    SolicitudActualizarUsuario,
    SolicitudCrearUsuario,
    UsuarioRespuesta,
)

router = APIRouter(dependencies=[Depends(requerir_administrador)])


@router.get(
    "",
    response_model=RespuestaListaUsuarios,
    summary="Listar usuarios",
    description="Lista paginada, filtrable por rol y por texto en nombre, apellidos o correo.",
    operation_id="listar_usuarios",
    responses=respuestas_error(401, 403),
)
def ruta_listar_usuarios(
    pagina: int = Query(default=1, ge=1),
    tamano_pagina: int = Query(default=20, ge=1, le=100),
    rol: RolUsuario | None = Query(default=None),
    busqueda: str | None = Query(default=None, max_length=100),
    sesion_bd: Session = Depends(get_db),
):
    return listar_usuarios(sesion_bd, pagina, tamano_pagina, rol, busqueda)


@router.post(
    "",
    response_model=UsuarioRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un usuario",
    description="El administrador puede crear cuentas con cualquier rol.",
    operation_id="crear_usuario",
    responses=respuestas_error(401, 403, 409, 422),
)
def ruta_crear_usuario(datos: SolicitudCrearUsuario, sesion_bd: Session = Depends(get_db)):
    return crear_usuario(sesion_bd, datos)


@router.get(
    "/{usuario_id}",
    response_model=UsuarioRespuesta,
    summary="Consultar un usuario",
    operation_id="consultar_usuario",
    responses=respuestas_error(401, 403, 404),
)
def ruta_consultar_usuario(usuario_id: uuid.UUID, sesion_bd: Session = Depends(get_db)):
    return obtener_usuario(sesion_bd, usuario_id)


@router.patch(
    "/{usuario_id}",
    response_model=UsuarioRespuesta,
    summary="Actualizar un usuario",
    description="Cambia nombres, rol o estado activo. Solo se aplican los campos enviados.",
    operation_id="actualizar_usuario",
    responses=respuestas_error(401, 403, 404, 409, 422),
)
def ruta_actualizar_usuario(
    usuario_id: uuid.UUID,
    datos: SolicitudActualizarUsuario,
    administrador: Usuario = Depends(requerir_administrador),
    sesion_bd: Session = Depends(get_db),
):
    return actualizar_usuario(sesion_bd, administrador, usuario_id, datos)
