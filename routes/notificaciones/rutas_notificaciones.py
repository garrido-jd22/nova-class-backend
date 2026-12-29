"""Notificaciones de la campana: listar y marcar como leídas."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from controllers.notificaciones.servicio_notificaciones import (
    listar_notificaciones,
    marcar_leida,
    marcar_todas_leidas,
)
from database.database import get_db
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.notificaciones.esquemas_notificaciones import ListaNotificaciones

router = APIRouter()


@router.get(
    "",
    response_model=ListaNotificaciones,
    summary="Listar mis notificaciones",
    description="Las más recientes primero y el total sin leer. Al consultarlas se crean los recordatorios pendientes.",
    operation_id="listar_notificaciones",
    responses=respuestas_error(401),
)
def ruta_listar(
    limite: int = Query(default=20, ge=1, le=50),
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return listar_notificaciones(sesion_bd, usuario, limite)


@router.post(
    "/leidas",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Marcar todas como leídas",
    operation_id="marcar_notificaciones_leidas",
    responses=respuestas_error(401),
)
def ruta_marcar_todas(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    marcar_todas_leidas(sesion_bd, usuario)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{notificacion_id}/leida",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Marcar una como leída",
    operation_id="marcar_notificacion_leida",
    responses=respuestas_error(401),
)
def ruta_marcar(
    notificacion_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    marcar_leida(sesion_bd, usuario, notificacion_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
