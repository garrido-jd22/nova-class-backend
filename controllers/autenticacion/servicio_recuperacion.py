"""Recuperación de contraseña con token de un solo uso enviado por correo."""

import logging
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from config import obtener_configuracion
from controllers.autenticacion.servicio_contrasena import generar_hash
from controllers.autenticacion.servicio_otp import desbloquear
from controllers.autenticacion.servicio_tokens import calcular_hash
from controllers.correo.mensajes_correo import correo_contrasena_cambiada, correo_recuperar_contrasena
from controllers.correo.servicio_correo import MensajeCorreo
from exceptions.excepciones_autenticacion import TokenRecuperacionInvalido
from models.autenticacion.sesion_usuario import SesionUsuario
from models.autenticacion.token_recuperacion import TokenRecuperacion
from models.autenticacion.usuario import Usuario
from utils.fechas import ahora_utc, asegurar_utc

logger = logging.getLogger("novaclass.recuperacion")

# Evita que se use el formulario para inundar el buzón de alguien.
SEGUNDOS_ENTRE_SOLICITUDES = 60


def solicitar_recuperacion(sesion_bd: Session, correo: str) -> MensajeCorreo | None:
    """Genera un token y devuelve el correo a enviar, o `None` si no corresponde enviar nada.

    La respuesta HTTP es la misma exista o no la cuenta, para no revelar qué correos están registrados.
    """
    usuario = sesion_bd.scalar(select(Usuario).where(Usuario.correo == correo))
    if usuario is None or not usuario.activo:
        return None

    ahora = ahora_utc()
    ultimo = sesion_bd.scalar(
        select(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id)
        .order_by(TokenRecuperacion.fecha_creacion.desc())
        .limit(1)
    )
    if ultimo is not None and asegurar_utc(ultimo.fecha_creacion) > ahora - timedelta(seconds=SEGUNDOS_ENTRE_SOLICITUDES):
        logger.info("Solicitud de recuperación ignorada por frecuencia usuario_id=%s", usuario.id)
        return None

    # Solo el enlace más reciente sirve.
    sesion_bd.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    configuracion = obtener_configuracion()
    token = secrets.token_urlsafe(32)
    sesion_bd.add(
        TokenRecuperacion(
            usuario_id=usuario.id,
            hash_token=calcular_hash(token),
            expira_en=ahora + timedelta(minutes=configuracion.minutos_token_recuperacion),
        )
    )
    sesion_bd.commit()
    logger.info("Token de recuperación emitido usuario_id=%s", usuario.id)
    return correo_recuperar_contrasena(
        usuario.correo, usuario.nombres, token, configuracion.minutos_token_recuperacion
    )


def restablecer_contrasena(sesion_bd: Session, token: str, contrasena_nueva: str) -> MensajeCorreo:
    """Cambia la contraseña, invalida el token y cierra todas las sesiones del usuario."""
    registro = sesion_bd.scalar(select(TokenRecuperacion).where(TokenRecuperacion.hash_token == calcular_hash(token)))
    ahora = ahora_utc()
    if registro is None or registro.usado_en is not None or asegurar_utc(registro.expira_en) <= ahora:
        raise TokenRecuperacionInvalido()

    usuario = registro.usuario
    if not usuario.activo:
        raise TokenRecuperacionInvalido()

    usuario.contrasena_hash = generar_hash(contrasena_nueva)
    # Probó su identidad con el enlace del correo: también se levanta un bloqueo por intentos.
    desbloquear(sesion_bd, usuario)
    registro.usado_en = ahora
    sesion_bd.execute(
        update(SesionUsuario)
        .where(SesionUsuario.usuario_id == usuario.id, SesionUsuario.revocada_en.is_(None))
        .values(revocada_en=ahora)
    )
    sesion_bd.commit()
    logger.info("Contraseña restablecida usuario_id=%s", usuario.id)
    return correo_contrasena_cambiada(usuario.correo, usuario.nombres)
