"""Registro, inicio de sesión, renovación y cierre de sesión."""

import logging
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from controllers.autenticacion.servicio_contrasena import HASH_FICTICIO, generar_hash, verificar_contrasena
from controllers.autenticacion.servicio_otp import desafio_de_cuenta_bloqueada, registrar_intento_fallido
from controllers.autenticacion.servicio_tokens import TokensSesion, crear_sesion, revocar_sesion, rotar_sesion
from controllers.correo.servicio_correo import MensajeCorreo
from models.autenticacion.desafio_otp import DesafioOtp
from exceptions.excepciones_autenticacion import CredencialesInvalidas, UsuarioInactivo
from models.autenticacion.usuario import RolUsuario, Usuario
from schemas.autenticacion.esquemas_autenticacion import SolicitudInicioSesion
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.autenticacion")


def correo_registrado(sesion_bd: Session, correo: str) -> bool:
    return sesion_bd.scalar(select(func.count()).select_from(Usuario).where(Usuario.correo == correo)) > 0


@dataclass
class ResultadoInicioSesion:
    """Sesión creada, o desafío OTP cuando la cuenta está bloqueada por intentos fallidos."""

    usuario: Usuario
    tokens: TokensSesion | None = None
    desafio: DesafioOtp | None = None
    correo_por_enviar: MensajeCorreo | None = None


def iniciar_sesion(sesion_bd: Session, datos: SolicitudInicioSesion) -> ResultadoInicioSesion:
    usuario = sesion_bd.scalar(select(Usuario).where(Usuario.correo == datos.correo))
    if usuario is None:
        verificar_contrasena(datos.contrasena, HASH_FICTICIO)
        raise CredencialesInvalidas()

    # Una cuenta bloqueada no vuelve a evaluar la contraseña hasta validar el código del correo.
    if usuario.bloqueado_en is not None and usuario.activo:
        desafio, mensaje = desafio_de_cuenta_bloqueada(sesion_bd, usuario)
        sesion_bd.commit()
        return ResultadoInicioSesion(usuario=usuario, desafio=desafio, correo_por_enviar=mensaje)

    if not verificar_contrasena(datos.contrasena, usuario.contrasena_hash):
        bloqueo = registrar_intento_fallido(sesion_bd, usuario) if usuario.activo else None
        sesion_bd.commit()
        if bloqueo is None:
            raise CredencialesInvalidas()
        desafio, mensaje = bloqueo
        return ResultadoInicioSesion(usuario=usuario, desafio=desafio, correo_por_enviar=mensaje)
    if not usuario.activo:
        raise UsuarioInactivo()

    usuario.intentos_fallidos = 0
    usuario.ultimo_acceso = ahora_utc()
    tokens = crear_sesion(sesion_bd, usuario)
    sesion_bd.commit()
    return ResultadoInicioSesion(usuario=usuario, tokens=tokens)


def iniciar_sesion_tras_otp(sesion_bd: Session, usuario: Usuario) -> TokensSesion:
    """Crea la sesión después de validar el código (la cuenta ya quedó desbloqueada)."""
    usuario.ultimo_acceso = ahora_utc()
    tokens = crear_sesion(sesion_bd, usuario)
    sesion_bd.commit()
    return tokens


def renovar_sesion(sesion_bd: Session, refresco: str) -> tuple[Usuario, TokensSesion]:
    usuario, tokens = rotar_sesion(sesion_bd, refresco)
    if not usuario.activo:
        sesion_bd.rollback()
        raise UsuarioInactivo()
    sesion_bd.commit()
    return usuario, tokens


def cerrar_sesion(sesion_bd: Session, refresco: str | None) -> None:
    if refresco:
        revocar_sesion(sesion_bd, refresco)
        sesion_bd.commit()
