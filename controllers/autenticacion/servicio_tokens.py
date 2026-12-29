"""Tokens de acceso (JWT) y sesiones con token de refresco rotatorio."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import obtener_configuracion
from exceptions.excepciones_autenticacion import SesionInvalida
from models.autenticacion.sesion_usuario import SesionUsuario
from models.autenticacion.usuario import Usuario
from utils.fechas import ahora_utc, asegurar_utc

TIPO_ACCESO = "acceso"


@dataclass(frozen=True)
class TokensSesion:
    acceso: str
    acceso_expira_en: datetime
    refresco: str
    refresco_expira_en: datetime


def calcular_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def crear_token_acceso(usuario: Usuario) -> tuple[str, datetime]:
    configuracion = obtener_configuracion()
    expira_en = ahora_utc() + timedelta(minutes=configuracion.minutos_token_acceso)
    contenido = {
        "sub": str(usuario.id),
        "rol": usuario.rol.value,
        "tipo": TIPO_ACCESO,
        "exp": expira_en,
        "iat": ahora_utc(),
    }
    return jwt.encode(contenido, configuracion.jwt_secreto, algorithm=configuracion.jwt_algoritmo), expira_en


def decodificar_token_acceso(token: str) -> uuid.UUID:
    """Valida firma, vencimiento y tipo; devuelve el id del usuario."""
    configuracion = obtener_configuracion()
    try:
        contenido = jwt.decode(
            token,
            configuracion.jwt_secreto,
            algorithms=[configuracion.jwt_algoritmo],
            options={"require": ["sub", "exp", "tipo"]},
        )
        if contenido["tipo"] != TIPO_ACCESO:
            raise SesionInvalida()
        return uuid.UUID(contenido["sub"])
    except (jwt.PyJWTError, ValueError) as error:
        raise SesionInvalida() from error


def crear_sesion(sesion_bd: Session, usuario: Usuario) -> TokensSesion:
    """Registra una sesión nueva y emite su par de tokens. No hace commit."""
    configuracion = obtener_configuracion()
    refresco = secrets.token_urlsafe(48)
    refresco_expira_en = ahora_utc() + timedelta(days=configuracion.dias_token_refresco)
    sesion_bd.add(
        SesionUsuario(usuario_id=usuario.id, hash_refresco=calcular_hash(refresco), expira_en=refresco_expira_en)
    )
    acceso, acceso_expira_en = crear_token_acceso(usuario)
    return TokensSesion(acceso, acceso_expira_en, refresco, refresco_expira_en)


def obtener_sesion_vigente(sesion_bd: Session, refresco: str) -> SesionUsuario:
    registro = sesion_bd.scalar(select(SesionUsuario).where(SesionUsuario.hash_refresco == calcular_hash(refresco)))
    if registro is None or registro.revocada_en is not None or asegurar_utc(registro.expira_en) <= ahora_utc():
        raise SesionInvalida()
    return registro


def rotar_sesion(sesion_bd: Session, refresco: str) -> tuple[Usuario, TokensSesion]:
    """Revoca el token de refresco usado y emite uno nuevo (rotación). No hace commit."""
    registro = obtener_sesion_vigente(sesion_bd, refresco)
    registro.revocada_en = ahora_utc()
    usuario = registro.usuario
    return usuario, crear_sesion(sesion_bd, usuario)


def revocar_sesion(sesion_bd: Session, refresco: str) -> None:
    """Cierra la sesión del dispositivo actual si existe. No hace commit."""
    registro = sesion_bd.scalar(select(SesionUsuario).where(SesionUsuario.hash_refresco == calcular_hash(refresco)))
    if registro is not None and registro.revocada_en is None:
        registro.revocada_en = ahora_utc()
