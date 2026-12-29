"""Errores de cuestionarios y exámenes."""

from fastapi import status

from exceptions.excepcion_aplicacion import ExcepcionAplicacion


class CuestionarioPendiente(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "CUESTIONARIO_PENDIENTE",
            "Aprueba el cuestionario de la lección para completarla.",
            status.HTTP_409_CONFLICT,
        )


class SinIntentosDisponibles(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "SIN_INTENTOS",
            "Ya usaste todos los intentos de este cuestionario.",
            status.HTTP_409_CONFLICT,
        )


class RespuestaInvalida(ExcepcionAplicacion):
    def __init__(self, mensaje: str = "Alguna respuesta no corresponde a las preguntas del cuestionario.") -> None:
        super().__init__("RESPUESTA_INVALIDA", mensaje, status.HTTP_422_UNPROCESSABLE_CONTENT)


class TipoContenidoInvalido(ExcepcionAplicacion):
    def __init__(self, mensaje: str = "Esta acción no aplica a este tipo de contenido.") -> None:
        super().__init__("TIPO_CONTENIDO_INVALIDO", mensaje, status.HTTP_409_CONFLICT)


class ExamenPendiente(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "EXAMEN_PENDIENTE",
            "Este examen se completa cuando el docente aprueba tu entrega.",
            status.HTTP_409_CONFLICT,
        )


class EntregaNoPermitida(ExcepcionAplicacion):
    def __init__(self, mensaje: str) -> None:
        super().__init__("ENTREGA_NO_PERMITIDA", mensaje, status.HTTP_409_CONFLICT)


class EntregaInvalida(ExcepcionAplicacion):
    def __init__(self, mensaje: str) -> None:
        super().__init__("ENTREGA_INVALIDA", mensaje, status.HTTP_422_UNPROCESSABLE_CONTENT)


class AdjuntoMuyPesado(ExcepcionAplicacion):
    def __init__(self, megas: int) -> None:
        super().__init__(
            "ADJUNTO_MUY_PESADO",
            f"Cada archivo puede pesar como máximo {megas} MB.",
            status.HTTP_413_CONTENT_TOO_LARGE,
        )


class EntregaYaRevisada(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("ENTREGA_YA_REVISADA", "Esta entrega ya fue revisada.", status.HTTP_409_CONFLICT)
