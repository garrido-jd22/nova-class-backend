"""Errores del constructor de cursos."""

from fastapi import status

from exceptions.excepcion_aplicacion import ExcepcionAplicacion


class CursoSinPermiso(ExcepcionAplicacion):
    def __init__(self, mensaje: str = "No puedes editar este curso.") -> None:
        super().__init__("CURSO_SIN_PERMISO", mensaje, status.HTTP_403_FORBIDDEN)


class CursoIncompleto(ExcepcionAplicacion):
    def __init__(self, mensaje: str = "Agrega al menos un módulo con una lección antes de publicar.") -> None:
        super().__init__("CURSO_INCOMPLETO", mensaje, status.HTTP_409_CONFLICT)


class OrdenInvalido(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "ORDEN_INVALIDO", "La lista debe incluir exactamente todos los elementos.", status.HTTP_422_UNPROCESSABLE_CONTENT
        )


class CoDocenteInvalido(ExcepcionAplicacion):
    def __init__(self, mensaje: str) -> None:
        super().__init__("CO_DOCENTE_INVALIDO", mensaje, status.HTTP_409_CONFLICT)


class ArchivoLeccionInvalido(ExcepcionAplicacion):
    def __init__(self, mensaje: str) -> None:
        super().__init__("ARCHIVO_INVALIDO", mensaje, status.HTTP_422_UNPROCESSABLE_CONTENT)


class ArchivoLeccionMuyPesado(ExcepcionAplicacion):
    def __init__(self, megas: int) -> None:
        super().__init__(
            "ARCHIVO_MUY_PESADO", f"El archivo supera el máximo de {megas} MB.", status.HTTP_413_CONTENT_TOO_LARGE
        )


class ArchivoLeccionPendiente(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "ARCHIVO_NO_SUBIDO", "El archivo todavía no llegó al almacenamiento. Vuelve a subirlo.", status.HTTP_409_CONFLICT
        )
