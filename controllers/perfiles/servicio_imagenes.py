"""Procesa las imágenes del perfil: valida, corrige la orientación, recorta y convierte a WebP.

Volver a codificar la imagen descarta los metadatos (como la ubicación GPS de una foto).
"""

import io
from dataclasses import dataclass

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from config import obtener_configuracion
from exceptions.excepciones_perfiles import ImagenInvalida, ImagenMuyPesada

FORMATOS_ADMITIDOS = {"JPEG", "PNG", "WEBP"}
# Evita imágenes gigantes que agoten la memoria al descomprimirlas.
Image.MAX_IMAGE_PIXELS = 40_000_000


@dataclass(frozen=True)
class TipoImagen:
    carpeta: str
    ancho: int
    alto: int


FOTO = TipoImagen(carpeta="perfiles/fotos", ancho=400, alto=400)
PORTADA = TipoImagen(carpeta="perfiles/portadas", ancho=1500, alto=500)
# 16:9, como se muestra en las tarjetas del catálogo y en la cabecera del curso.
PORTADA_CURSO = TipoImagen(carpeta="cursos/portadas", ancho=1280, alto=720)


def limite_bytes() -> int:
    return obtener_configuracion().megas_maximos_imagen * 1024 * 1024


async def leer_imagen_limitada(archivo: UploadFile) -> bytes:
    """Lee el archivo sin pasar del límite, para no cargar en memoria archivos enormes."""
    limite = limite_bytes()
    contenido = await archivo.read(limite + 1)
    if len(contenido) > limite:
        raise ImagenMuyPesada(obtener_configuracion().megas_maximos_imagen)
    return contenido


def procesar_imagen(contenido: bytes, tipo: TipoImagen) -> bytes:
    if len(contenido) > limite_bytes():
        raise ImagenMuyPesada(obtener_configuracion().megas_maximos_imagen)
    try:
        with Image.open(io.BytesIO(contenido)) as imagen:
            if imagen.format not in FORMATOS_ADMITIDOS:
                raise ImagenInvalida()
            imagen = ImageOps.exif_transpose(imagen)
            imagen = imagen.convert("RGBA" if imagen.mode in {"RGBA", "LA", "P"} else "RGB")
            recortada = ImageOps.fit(imagen, (tipo.ancho, tipo.alto), method=Image.Resampling.LANCZOS)
            salida = io.BytesIO()
            recortada.save(salida, format="WEBP", quality=85, method=4)
            return salida.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise ImagenInvalida() from error
