"""Errores de la conversación de las lecciones."""

from fastapi import status

from exceptions.excepcion_aplicacion import ExcepcionAplicacion


class MensajeSinPermiso(ExcepcionAplicacion):
    def __init__(self, mensaje: str = "No puedes cambiar este mensaje.") -> None:
        super().__init__("MENSAJE_SIN_PERMISO", mensaje, status.HTTP_403_FORBIDDEN)


class RespuestaNoDestacable(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "RESPUESTA_NO_DESTACABLE",
            "Solo se puede destacar una respuesta a una pregunta.",
            status.HTTP_409_CONFLICT,
        )
