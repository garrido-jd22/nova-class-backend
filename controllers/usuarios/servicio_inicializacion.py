"""Creación del administrador inicial al arrancar la aplicación."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import obtener_configuracion
from controllers.autenticacion.servicio_contrasena import generar_hash
from models.autenticacion.usuario import RolUsuario, Usuario

logger = logging.getLogger("novaclass.inicializacion")


def inicializar_administrador(sesion_bd: Session) -> bool:
    """Crea el administrador de ADMIN_CORREO si todavía no existe ningún administrador."""
    configuracion = obtener_configuracion()
    if not configuracion.admin_correo or not configuracion.admin_contrasena:
        logger.warning("ADMIN_CORREO o ADMIN_CONTRASENA vacíos: no se crea administrador inicial")
        return False

    existe = sesion_bd.scalar(
        select(func.count()).select_from(Usuario).where(Usuario.rol == RolUsuario.ADMINISTRADOR)
    )
    if existe:
        return False

    sesion_bd.add(
        Usuario(
            correo=configuracion.admin_correo.strip().lower(),
            nombres=configuracion.admin_nombres,
            contrasena_hash=generar_hash(configuracion.admin_contrasena),
            rol=RolUsuario.ADMINISTRADOR,
        )
    )
    sesion_bd.commit()
    logger.info("Administrador inicial creado")
    return True
