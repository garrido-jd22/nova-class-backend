"""Imitación local de las URLs firmadas de R2, para desarrollar sin conexión a Cloudflare.

Solo existe con `ALMACENAMIENTO=local`. El token de la URL ya trae el permiso: estas rutas no
leen la sesión, igual que una URL firmada de R2.
"""

from fastapi import APIRouter, Request, status
from fastapi.responses import FileResponse, Response

from controllers.almacenamiento import tokens_locales
from controllers.perfiles import servicio_almacenamiento
from exceptions.excepcion_aplicacion import ExcepcionAplicacion, RecursoNoEncontrado

router = APIRouter()


class TokenArchivoInvalido(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("URL_VENCIDA", "El enlace del archivo venció o no es válido.", status.HTTP_403_FORBIDDEN)


@router.get("/{token}", include_in_schema=False)
def ruta_leer(token: str):
    datos = tokens_locales.leer(token, "leer")
    if datos is None:
        raise TokenArchivoInvalido()
    ruta = servicio_almacenamiento.ruta_absoluta(datos["clave"], privado=True)
    if ruta is None or not ruta.is_file():
        raise RecursoNoEncontrado("archivo")
    # FileResponse responde a peticiones Range: el video se puede adelantar sin descargarlo todo.
    return FileResponse(
        ruta,
        media_type=datos.get("mime") or "application/octet-stream",
        headers={
            "Content-Disposition": datos.get("disp") or "inline",
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/{token}", include_in_schema=False, status_code=status.HTTP_200_OK)
async def ruta_subir(token: str, request: Request):
    datos = tokens_locales.leer(token, "subir")
    if datos is None:
        raise TokenArchivoInvalido()
    tipo = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if tipo != datos.get("mime"):
        return Response("Content-Type distinto al autorizado.", status_code=status.HTTP_400_BAD_REQUEST)
    destino = servicio_almacenamiento.ruta_absoluta(datos["clave"], privado=True)
    if destino is None:
        raise TokenArchivoInvalido()
    destino.parent.mkdir(parents=True, exist_ok=True)
    maximo = int(datos.get("max") or 0)
    recibidos = 0
    temporal = destino.with_suffix(destino.suffix + ".parcial")
    try:
        with temporal.open("wb") as escritor:
            async for bloque in request.stream():
                recibidos += len(bloque)
                if recibidos > maximo:
                    raise ValueError
                escritor.write(bloque)
    except ValueError:
        temporal.unlink(missing_ok=True)
        return Response("El archivo supera el tamaño autorizado.", status_code=status.HTTP_413_CONTENT_TOO_LARGE)
    temporal.replace(destino)
    return Response(status_code=status.HTTP_200_OK)
