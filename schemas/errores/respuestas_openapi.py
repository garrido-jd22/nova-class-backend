"""Respuestas de error reutilizables para documentar las rutas en Swagger."""

from typing import Any

from schemas.errores.esquemas_errores import RespuestaError

DESCRIPCIONES_ERROR = {
    400: "Solicitud inválida.",
    401: "No autenticado o sesión vencida.",
    403: "Sin permisos para esta acción.",
    404: "Recurso no encontrado.",
    409: "Conflicto con el estado actual del recurso.",
    413: "El archivo supera el tamaño permitido.",
    422: "Datos de entrada inválidos.",
    429: "Demasiadas solicitudes; espera antes de reintentar.",
    500: "Error interno no controlado.",
    503: "Servicio o base de datos no disponible.",
}


def respuestas_error(*codigos_http: int) -> dict[int | str, dict[str, Any]]:
    """Construye el bloque `responses` de una ruta con el esquema `RespuestaError`."""
    return {
        codigo: {"model": RespuestaError, "description": DESCRIPCIONES_ERROR.get(codigo, "Error.")}
        for codigo in codigos_http
    }
