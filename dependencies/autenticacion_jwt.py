"""Obtiene el usuario autenticado desde la cookie de sesión o el encabezado Authorization."""

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from controllers.autenticacion.servicio_cookies import COOKIE_ACCESO
from controllers.autenticacion.servicio_tokens import decodificar_token_acceso
from database.database import get_db
from exceptions.excepciones_autenticacion import NoAutenticado, SesionInvalida, UsuarioInactivo
from models.autenticacion.usuario import Usuario

# auto_error=False: el token también puede llegar por cookie (frontend). El encabezado sirve para Swagger.
esquema_bearer = HTTPBearer(
    auto_error=False,
    scheme_name="TokenAcceso",
    description="Pega el `token_acceso` que devuelve **Iniciar sesión**.",
)


def obtener_usuario_actual(
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
    sesion_bd: Session = Depends(get_db),
) -> Usuario:
    token = credenciales.credentials if credenciales else request.cookies.get(COOKIE_ACCESO)
    if not token:
        raise NoAutenticado()

    usuario = sesion_bd.get(Usuario, decodificar_token_acceso(token))
    if usuario is None:
        raise SesionInvalida()
    if not usuario.activo:
        raise UsuarioInactivo()
    return usuario
