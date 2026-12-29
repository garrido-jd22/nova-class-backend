"""Cookies httpOnly de la sesión. El JavaScript del navegador no puede leerlas."""

from fastapi import Response

from config import obtener_configuracion
from controllers.autenticacion.servicio_tokens import TokensSesion
from utils.fechas import ahora_utc

COOKIE_ACCESO = "nc_acceso"
COOKIE_REFRESCO = "nc_refresco"


def _opciones_base() -> dict:
    configuracion = obtener_configuracion()
    return {
        "httponly": True,
        "secure": configuracion.cookie_segura,
        "samesite": "lax",
        "domain": configuracion.cookie_dominio or None,
        "path": "/",
    }


def establecer_cookies_sesion(respuesta: Response, tokens: TokensSesion) -> None:
    """La cookie de acceso vence junto con el JWT, así el frontend sabe cuándo renovar."""
    ahora = ahora_utc()
    respuesta.set_cookie(
        COOKIE_ACCESO, tokens.acceso, max_age=int((tokens.acceso_expira_en - ahora).total_seconds()), **_opciones_base()
    )
    respuesta.set_cookie(
        COOKIE_REFRESCO,
        tokens.refresco,
        max_age=int((tokens.refresco_expira_en - ahora).total_seconds()),
        **_opciones_base(),
    )


def limpiar_cookies_sesion(respuesta: Response) -> None:
    opciones = _opciones_base()
    for nombre in (COOKIE_ACCESO, COOKIE_REFRESCO):
        respuesta.delete_cookie(
            nombre,
            path=opciones["path"],
            domain=opciones["domain"],
            secure=opciones["secure"],
            httponly=True,
            samesite="lax",
        )
