"""Excepción base y manejadores HTTP uniformes de la aplicación."""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("novaclass.excepciones")


class ExcepcionAplicacion(Exception):
    """Error controlado del dominio, traducido a JSON sin exponer detalles internos.

    Args:
        codigo: Código estable y legible por clientes.
        mensaje: Mensaje seguro en español.
        estado_http: Código HTTP que representa el error.
        detalles: Información opcional y no sensible.
    """

    def __init__(self, codigo: str, mensaje: str, estado_http: int, detalles: Any | None = None) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.estado_http = estado_http
        self.detalles = detalles


class RecursoNoEncontrado(ExcepcionAplicacion):
    def __init__(self, recurso: str = "recurso") -> None:
        super().__init__("RECURSO_NO_ENCONTRADO", f"No se encontró el {recurso}.", status.HTTP_404_NOT_FOUND)


class BaseDatosNoDisponible(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "BASE_DATOS_NO_DISPONIBLE",
            "No fue posible conectar con la base de datos. Intenta de nuevo en unos segundos.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def _respuesta(estado_http: int, codigo: str, mensaje: str, detalles: Any | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=estado_http,
        content=jsonable_encoder({"codigo": codigo, "mensaje": mensaje, "detalles": detalles}),
    )


def registrar_manejadores_excepciones(aplicacion: FastAPI) -> None:
    """Registra los traductores de excepciones a la respuesta `RespuestaError`."""

    @aplicacion.exception_handler(ExcepcionAplicacion)
    async def manejar_excepcion_aplicacion(_: Request, error: ExcepcionAplicacion) -> JSONResponse:
        return _respuesta(error.estado_http, error.codigo, error.mensaje, error.detalles)

    @aplicacion.exception_handler(RequestValidationError)
    async def manejar_validacion(_: Request, error: RequestValidationError) -> JSONResponse:
        campos = [
            {"campo": ".".join(str(parte) for parte in item["loc"][1:]), "mensaje": item["msg"]}
            for item in error.errors()
        ]
        return _respuesta(422, "DATOS_INVALIDOS", "Revisa los datos enviados.", campos)

    @aplicacion.exception_handler(StarletteHTTPException)
    async def manejar_http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        codigo = "RECURSO_NO_ENCONTRADO" if error.status_code == 404 else f"HTTP_{error.status_code}"
        return _respuesta(error.status_code, codigo, str(error.detail))

    @aplicacion.exception_handler(OperationalError)
    async def manejar_conexion_bd(_: Request, error: OperationalError) -> JSONResponse:
        logger.error("Base de datos no disponible tipo=%s", type(error.orig).__name__)
        bd = BaseDatosNoDisponible()
        return _respuesta(bd.estado_http, bd.codigo, bd.mensaje)

    @aplicacion.exception_handler(SQLAlchemyError)
    async def manejar_sqlalchemy(_: Request, error: SQLAlchemyError) -> JSONResponse:
        logger.exception("Error de base de datos no controlado tipo=%s", type(error).__name__)
        return _respuesta(500, "ERROR_BASE_DATOS", "No fue posible completar la operación.")

    @aplicacion.exception_handler(Exception)
    async def manejar_inesperado(_: Request, error: Exception) -> JSONResponse:
        logger.exception("Error inesperado tipo=%s", type(error).__name__)
        return _respuesta(500, "ERROR_INTERNO", "Ocurrió un error inesperado.")
