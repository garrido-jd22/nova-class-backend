"""Bloqueo por intentos fallidos y código OTP de 5 dígitos enviado por correo.

Mismo enfoque que notify-service: el código se guarda como HMAC ligado al desafío,
vence en pocos minutos, admite pocos intentos y su reenvío tiene límites.
"""

import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from config import obtener_configuracion
from controllers.correo.mensajes_correo import correo_codigo_desbloqueo
from controllers.correo.servicio_correo import MensajeCorreo
from exceptions.excepciones_autenticacion import (
    CodigoOtpInvalido,
    CodigoOtpVencido,
    DemasiadasSolicitudes,
    DesafioOtpInvalido,
)
from models.autenticacion.desafio_otp import DesafioOtp
from models.autenticacion.usuario import Usuario
from utils.fechas import ahora_utc, asegurar_utc

logger = logging.getLogger("novaclass.otp")

MAXIMO_INTENTOS_LOGIN = 5
MINUTOS_VIGENCIA_OTP = 5
MAXIMO_INTENTOS_OTP = 5
SEGUNDOS_ENTRE_REENVIOS = 60
MAXIMO_ENVIOS_POR_HORA = 3


def _hash_codigo(desafio_id: uuid.UUID, codigo: str) -> str:
    """HMAC del código ligado al desafío, para que un código no sirva en otro."""
    clave = f"otp:{obtener_configuracion().jwt_secreto}".encode()
    return hmac.new(clave, f"{desafio_id}:{codigo}".encode(), hashlib.sha256).hexdigest()


def generar_codigo_con_limites(desafio) -> str:
    """Genera un código nuevo (invalida el anterior) aplicando los límites de envío.

    Sirve para cualquier registro con los campos de `DesafioOtp` (id, codigo_hash, expira_en,
    intentos, envios_en_ventana, inicio_ventana, ultimo_envio_en), como el registro pendiente.
    """
    ahora = ahora_utc()
    if desafio.ultimo_envio_en is not None:
        transcurridos = int((ahora - asegurar_utc(desafio.ultimo_envio_en)).total_seconds())
        if transcurridos < SEGUNDOS_ENTRE_REENVIOS:
            raise DemasiadasSolicitudes(SEGUNDOS_ENTRE_REENVIOS - transcurridos)
    if ahora - asegurar_utc(desafio.inicio_ventana) >= timedelta(hours=1):
        desafio.inicio_ventana = ahora
        desafio.envios_en_ventana = 0
    if desafio.envios_en_ventana >= MAXIMO_ENVIOS_POR_HORA:
        fin = asegurar_utc(desafio.inicio_ventana) + timedelta(hours=1)
        raise DemasiadasSolicitudes(max(1, int((fin - ahora).total_seconds())))

    codigo = f"{secrets.randbelow(100_000):05d}"
    desafio.codigo_hash = _hash_codigo(desafio.id, codigo)
    desafio.expira_en = ahora + timedelta(minutes=MINUTOS_VIGENCIA_OTP)
    desafio.intentos = 0
    desafio.envios_en_ventana += 1
    desafio.ultimo_envio_en = ahora
    return codigo


def comprobar_codigo(sesion_bd: Session, desafio, codigo: str) -> None:
    """Valida el código de un desafío. Cuenta los intentos fallidos y lo invalida al agotarlos."""
    if desafio.codigo_hash is None or desafio.expira_en is None or asegurar_utc(desafio.expira_en) <= ahora_utc():
        raise CodigoOtpVencido()
    if not hmac.compare_digest(_hash_codigo(desafio.id, codigo), desafio.codigo_hash):
        desafio.intentos += 1
        restantes = MAXIMO_INTENTOS_OTP - desafio.intentos
        if restantes <= 0:
            # Agotó los intentos: el código deja de servir y hay que pedir otro.
            desafio.codigo_hash = None
            desafio.expira_en = None
            sesion_bd.commit()
            raise CodigoOtpVencido()
        sesion_bd.commit()
        raise CodigoOtpInvalido(restantes)


def segundos_para_reenviar(desafio) -> int:
    if desafio.ultimo_envio_en is None:
        return 0
    return max(0, SEGUNDOS_ENTRE_REENVIOS - int((ahora_utc() - asegurar_utc(desafio.ultimo_envio_en)).total_seconds()))


def _emitir_codigo(desafio: DesafioOtp, usuario: Usuario) -> MensajeCorreo:
    """Código nuevo para desbloquear la cuenta y su correo."""
    codigo = generar_codigo_con_limites(desafio)
    logger.info("Código OTP emitido usuario_id=%s desafio_id=%s", usuario.id, desafio.id)
    return correo_codigo_desbloqueo(usuario.correo, usuario.nombres, codigo, MINUTOS_VIGENCIA_OTP)


def registrar_intento_fallido(sesion_bd: Session, usuario: Usuario) -> tuple[DesafioOtp, MensajeCorreo] | None:
    """Suma un intento. Al llegar al máximo bloquea la cuenta y crea el desafío con su código."""
    usuario.intentos_fallidos += 1
    if usuario.intentos_fallidos < MAXIMO_INTENTOS_LOGIN:
        return None
    usuario.bloqueado_en = ahora_utc()
    sesion_bd.execute(delete(DesafioOtp).where(DesafioOtp.usuario_id == usuario.id))
    desafio = DesafioOtp(id=uuid.uuid4(), usuario_id=usuario.id, intentos=0, envios_en_ventana=0, inicio_ventana=ahora_utc())
    sesion_bd.add(desafio)
    mensaje = _emitir_codigo(desafio, usuario)
    logger.warning("Inicio de sesión bloqueado por intentos fallidos usuario_id=%s", usuario.id)
    return desafio, mensaje


def desafio_de_cuenta_bloqueada(sesion_bd: Session, usuario: Usuario) -> tuple[DesafioOtp, MensajeCorreo | None]:
    """Cuenta ya bloqueada: devuelve su desafío. Si no existe (p. ej. se borró), crea uno y envía código."""
    desafio = sesion_bd.scalar(select(DesafioOtp).where(DesafioOtp.usuario_id == usuario.id))
    if desafio is not None:
        return desafio, None
    desafio = DesafioOtp(id=uuid.uuid4(), usuario_id=usuario.id, intentos=0, envios_en_ventana=0, inicio_ventana=ahora_utc())
    sesion_bd.add(desafio)
    return desafio, _emitir_codigo(desafio, usuario)


def _desafio_activo(sesion_bd: Session, desafio_id: uuid.UUID) -> DesafioOtp:
    desafio = sesion_bd.get(DesafioOtp, desafio_id)
    if desafio is None or desafio.usuario.bloqueado_en is None or not desafio.usuario.activo:
        raise DesafioOtpInvalido()
    return desafio


def reenviar_codigo(sesion_bd: Session, desafio_id: uuid.UUID) -> MensajeCorreo:
    desafio = _desafio_activo(sesion_bd, desafio_id)
    mensaje = _emitir_codigo(desafio, desafio.usuario)
    sesion_bd.commit()
    return mensaje


def verificar_codigo(sesion_bd: Session, desafio_id: uuid.UUID, codigo: str) -> Usuario:
    """Valida el código. Si es correcto desbloquea la cuenta y borra el desafío."""
    desafio = _desafio_activo(sesion_bd, desafio_id)
    comprobar_codigo(sesion_bd, desafio, codigo)

    usuario = desafio.usuario
    desbloquear(sesion_bd, usuario)
    logger.info("Cuenta desbloqueada con OTP usuario_id=%s", usuario.id)
    return usuario


def desbloquear(sesion_bd: Session, usuario: Usuario) -> None:
    """Reinicia los intentos y elimina el desafío (también al restablecer la contraseña)."""
    usuario.intentos_fallidos = 0
    usuario.bloqueado_en = None
    sesion_bd.execute(delete(DesafioOtp).where(DesafioOtp.usuario_id == usuario.id))


def enmascarar_correo(correo: str) -> str:
    """laura@correo.com → la***@correo.com"""
    usuario, _, dominio = correo.partition("@")
    return f"{usuario[:2]}***@{dominio}"
