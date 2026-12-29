"""Perfil: el propio (editar datos, foto y portada) y el público de cada docente."""

import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from controllers.perfiles.servicio_imagenes import FOTO, PORTADA, leer_imagen_limitada
from controllers.perfiles.servicio_perfiles import (
    actualizar_perfil,
    cambiar_imagen,
    consultar_mi_perfil,
    consultar_perfil_publico,
    quitar_imagen,
)
from database.database import get_db
from dependencies.autenticacion_jwt import obtener_usuario_actual
from models.autenticacion.usuario import Usuario
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.perfiles.esquemas_perfiles import MiPerfil, PerfilPublico, SolicitudActualizarPerfil

router_cuenta = APIRouter()
router_publico = APIRouter()

DESCRIPCION_IMAGEN = (
    "JPG, PNG o WebP de hasta `MEGAS_MAXIMOS_IMAGEN` MB. Se recorta al centro "
    "(foto 400×400, portada 1500×500) y se guarda como WebP sin metadatos."
)


@router_cuenta.get(
    "/perfil",
    response_model=MiPerfil,
    summary="Consultar mi perfil",
    operation_id="consultar_mi_perfil",
    responses=respuestas_error(401),
)
def ruta_mi_perfil(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    return consultar_mi_perfil(sesion_bd, usuario)


@router_cuenta.put(
    "/perfil",
    response_model=MiPerfil,
    summary="Actualizar mi perfil",
    description="Envía el perfil completo: formación, certificaciones, experiencia y redes reemplazan a las guardadas.",
    operation_id="actualizar_mi_perfil",
    responses=respuestas_error(401, 422),
)
def ruta_actualizar_perfil(
    datos: SolicitudActualizarPerfil,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return actualizar_perfil(sesion_bd, usuario, datos)


@router_cuenta.put(
    "/perfil/foto",
    response_model=MiPerfil,
    summary="Subir mi foto de perfil",
    description=DESCRIPCION_IMAGEN,
    operation_id="subir_foto_perfil",
    responses=respuestas_error(401, 413, 422),
)
async def ruta_subir_foto(
    archivo: UploadFile = File(description="Imagen JPG, PNG o WebP."),
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return cambiar_imagen(sesion_bd, usuario, await leer_imagen_limitada(archivo), FOTO)


@router_cuenta.delete(
    "/perfil/foto",
    response_model=MiPerfil,
    summary="Quitar mi foto de perfil",
    operation_id="quitar_foto_perfil",
    responses=respuestas_error(401),
)
def ruta_quitar_foto(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    return quitar_imagen(sesion_bd, usuario, FOTO)


@router_cuenta.put(
    "/perfil/portada",
    response_model=MiPerfil,
    summary="Subir mi imagen de portada",
    description=DESCRIPCION_IMAGEN,
    operation_id="subir_portada_perfil",
    responses=respuestas_error(401, 413, 422),
)
async def ruta_subir_portada(
    archivo: UploadFile = File(description="Imagen JPG, PNG o WebP."),
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return cambiar_imagen(sesion_bd, usuario, await leer_imagen_limitada(archivo), PORTADA)


@router_cuenta.delete(
    "/perfil/portada",
    response_model=MiPerfil,
    summary="Quitar mi imagen de portada",
    operation_id="quitar_portada_perfil",
    responses=respuestas_error(401),
)
def ruta_quitar_portada(usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)):
    return quitar_imagen(sesion_bd, usuario, PORTADA)


@router_publico.get(
    "/{usuario_id}",
    response_model=PerfilPublico,
    summary="Ver el perfil de un docente",
    description="Trayectoria, redes y cursos publicados que puedes ver. Los perfiles de estudiantes no son públicos.",
    operation_id="consultar_perfil",
    responses=respuestas_error(401, 404),
)
def ruta_perfil_publico(
    usuario_id: uuid.UUID,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    return consultar_perfil_publico(sesion_bd, usuario, usuario_id)
