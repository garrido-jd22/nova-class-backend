"""Registro en dos pasos: datos de la cuenta y luego el código enviado al correo.

La cuenta solo se crea cuando la persona demuestra que el correo existe y es suyo.
"""

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from controllers.autenticacion.controlador_autenticacion import correo_registrado
from controllers.autenticacion.servicio_contrasena import generar_hash
from controllers.autenticacion.servicio_otp import (
    MINUTOS_VIGENCIA_OTP,
    comprobar_codigo,
    generar_codigo_con_limites,
)
from controllers.autenticacion.servicio_tokens import TokensSesion, crear_sesion
from controllers.correo.mensajes_correo import correo_verificar_registro
from controllers.correo.servicio_correo import MensajeCorreo
from exceptions.excepciones_autenticacion import CorreoYaRegistrado, RegistroPendienteInvalido
from models.autenticacion.registro_pendiente import RegistroPendiente
from models.autenticacion.usuario import RolUsuario, Usuario
from schemas.autenticacion.esquemas_autenticacion import SolicitudRegistro
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.registro")


@dataclass
class RegistroIniciado:
    registro: RegistroPendiente
    correo: MensajeCorreo


def _mensaje(registro: RegistroPendiente) -> MensajeCorreo:
    codigo = generar_codigo_con_limites(registro)
    logger.info("Código de registro emitido registro_id=%s", registro.id)
    return correo_verificar_registro(registro.correo, registro.nombres, codigo, MINUTOS_VIGENCIA_OTP)


def iniciar_registro(sesion_bd: Session, datos: SolicitudRegistro) -> RegistroIniciado:
    """Guarda los datos y envía el código. Repetir el registro con el mismo correo actualiza los datos."""
    if correo_registrado(sesion_bd, datos.correo):
        raise CorreoYaRegistrado()
    registro = sesion_bd.scalar(select(RegistroPendiente).where(RegistroPendiente.correo == datos.correo))
    if registro is None:
        registro = RegistroPendiente(
            id=uuid.uuid4(), correo=datos.correo, intentos=0, envios_en_ventana=0, inicio_ventana=ahora_utc()
        )
        sesion_bd.add(registro)
    registro.nombres = datos.nombres.strip()
    registro.apellidos = datos.apellidos.strip()
    registro.contrasena_hash = generar_hash(datos.contrasena)
    registro.rol = datos.tipo_cuenta.value
    mensaje = _mensaje(registro)
    sesion_bd.commit()
    return RegistroIniciado(registro=registro, correo=mensaje)


def _registro(sesion_bd: Session, registro_id: uuid.UUID) -> RegistroPendiente:
    registro = sesion_bd.get(RegistroPendiente, registro_id)
    if registro is None:
        raise RegistroPendienteInvalido()
    return registro


def reenviar_codigo_registro(sesion_bd: Session, registro_id: uuid.UUID) -> MensajeCorreo:
    registro = _registro(sesion_bd, registro_id)
    mensaje = _mensaje(registro)
    sesion_bd.commit()
    return mensaje


def confirmar_registro(sesion_bd: Session, registro_id: uuid.UUID, codigo: str) -> tuple[Usuario, TokensSesion]:
    """Valida el código, crea la cuenta e inicia su sesión."""
    registro = _registro(sesion_bd, registro_id)
    comprobar_codigo(sesion_bd, registro, codigo)
    if correo_registrado(sesion_bd, registro.correo):
        sesion_bd.delete(registro)
        sesion_bd.commit()
        raise CorreoYaRegistrado()
    usuario = Usuario(
        correo=registro.correo,
        nombres=registro.nombres,
        apellidos=registro.apellidos,
        contrasena_hash=registro.contrasena_hash,
        rol=RolUsuario(registro.rol),
        ultimo_acceso=ahora_utc(),
    )
    sesion_bd.add(usuario)
    sesion_bd.delete(registro)
    sesion_bd.flush()
    tokens = crear_sesion(sesion_bd, usuario)
    sesion_bd.commit()
    logger.info("Cuenta registrada con correo verificado usuario_id=%s", usuario.id)
    return usuario, tokens
