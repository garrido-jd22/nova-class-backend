"""Inicio de sesión y registro con Google (Google Identity Services).

El navegador recibe de Google un ID token firmado y lo envía aquí. Se verifica la firma con
las llaves públicas de Google, que el token sea para nuestro Client ID y que el correo esté
verificado por Google. Con eso:
- Si ya hay una cuenta con ese correo, se inicia su sesión (y se vincula a Google).
- Si no existe, se crea como estudiante (o padre o madre) con una contraseña aleatoria;
  si luego quiere entrar con contraseña, la define con "¿Olvidaste tu contraseña?".
Google ya comprobó el correo, así que no hace falta el código de registro.
"""

import logging
import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import obtener_configuracion
from controllers.autenticacion.servicio_contrasena import generar_hash
from controllers.autenticacion.servicio_tokens import TokensSesion, crear_sesion
from exceptions.excepciones_autenticacion import CredencialGoogleInvalida, GoogleNoConfigurado, UsuarioInactivo
from models.autenticacion.usuario import RolUsuario, Usuario
from schemas.autenticacion.esquemas_autenticacion import SolicitudGoogle
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.google")

EMISORES = {"accounts.google.com", "https://accounts.google.com"}


@dataclass(frozen=True)
class IdentidadGoogle:
    sub: str
    correo: str
    nombres: str
    apellidos: str


def verificar_credencial(credencial: str, client_id: str) -> dict:
    """Valida firma, vencimiento y audiencia del ID token. Se reemplaza en las pruebas."""
    from google.auth.transport import requests as transporte
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credencial, transporte.Request(), client_id, clock_skew_in_seconds=10)


def _identidad(credencial: str) -> IdentidadGoogle:
    client_id = obtener_configuracion().google_client_id
    if not client_id:
        raise GoogleNoConfigurado()
    from google.auth.exceptions import GoogleAuthError

    try:
        datos = verificar_credencial(credencial, client_id)
    except (ValueError, GoogleAuthError) as error:
        logger.info("Credencial de Google rechazada motivo=%s", error)
        raise CredencialGoogleInvalida() from error
    if datos.get("iss") not in EMISORES or not datos.get("sub") or not datos.get("email"):
        raise CredencialGoogleInvalida()
    if datos.get("email_verified") is not True:
        raise CredencialGoogleInvalida("Tu correo de Google no está verificado.")
    nombres = (datos.get("given_name") or datos.get("name") or datos["email"].split("@")[0]).strip()[:120]
    return IdentidadGoogle(
        sub=str(datos["sub"]),
        correo=str(datos["email"]).strip().lower(),
        nombres=nombres or "Usuario",
        apellidos=(datos.get("family_name") or "").strip()[:120],
    )


def iniciar_con_google(sesion_bd: Session, datos: SolicitudGoogle) -> tuple[Usuario, TokensSesion, bool]:
    """Devuelve el usuario, su sesión y si la cuenta se acaba de crear."""
    identidad = _identidad(datos.credencial)
    usuario = sesion_bd.scalar(select(Usuario).where(Usuario.google_sub == identidad.sub))
    if usuario is None:
        usuario = sesion_bd.scalar(select(Usuario).where(Usuario.correo == identidad.correo))

    nueva = usuario is None
    if usuario is None:
        usuario = Usuario(
            correo=identidad.correo,
            nombres=identidad.nombres,
            apellidos=identidad.apellidos,
            contrasena_hash=generar_hash(secrets.token_urlsafe(32)),
            rol=RolUsuario(datos.tipo_cuenta.value),
            google_sub=identidad.sub,
        )
        sesion_bd.add(usuario)
        sesion_bd.flush()
    else:
        if not usuario.activo:
            raise UsuarioInactivo()
        usuario.google_sub = usuario.google_sub or identidad.sub
        # Google acaba de demostrar que la persona es dueña del correo: se levanta el bloqueo.
        usuario.intentos_fallidos = 0
        usuario.bloqueado_en = None

    usuario.ultimo_acceso = ahora_utc()
    tokens = crear_sesion(sesion_bd, usuario)
    sesion_bd.commit()
    logger.info("Sesión con Google usuario_id=%s cuenta_nueva=%s", usuario.id, nueva)
    return usuario, tokens, nueva
