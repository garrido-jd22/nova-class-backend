"""Errores del perfil y de las imágenes subidas."""

from fastapi import status

from exceptions.excepcion_aplicacion import ExcepcionAplicacion


class ImagenInvalida(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "IMAGEN_INVALIDA", "Sube una imagen JPG, PNG o WebP.", status.HTTP_422_UNPROCESSABLE_CONTENT
        )


class ImagenMuyPesada(ExcepcionAplicacion):
    def __init__(self, megas: int) -> None:
        super().__init__(
            "IMAGEN_MUY_PESADA",
            f"La imagen pesa más de {megas} MB.",
            status.HTTP_413_CONTENT_TOO_LARGE,
            {"megas_maximos": megas},
        )
