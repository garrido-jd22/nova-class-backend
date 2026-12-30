"""Cliente de Cloudflare R2 (API compatible con S3).

boto3 se importa al crear el cliente, así el modo local no lo necesita para arrancar.
Las URLs firmadas se generan sin llamar a la red: la firma se calcula con las llaves.
"""

from functools import lru_cache
from typing import Any

from config import obtener_configuracion


class R2SinConfigurar(RuntimeError):
    """Faltan variables R2_* con ALMACENAMIENTO=r2."""


def _endpoint() -> str:
    configuracion = obtener_configuracion()
    if configuracion.r2_endpoint:
        return configuracion.r2_endpoint.rstrip("/")
    return f"https://{configuracion.r2_account_id}.r2.cloudflarestorage.com"


def validar_configuracion() -> None:
    """Se llama al arrancar con ALMACENAMIENTO=r2 para fallar pronto si falta algo."""
    configuracion = obtener_configuracion()
    faltan = [
        nombre
        for nombre, valor in (
            ("R2_ACCOUNT_ID", configuracion.r2_account_id or configuracion.r2_endpoint),
            ("R2_ACCESS_KEY_ID", configuracion.r2_access_key_id),
            ("R2_SECRET_ACCESS_KEY", configuracion.r2_secret_access_key),
            ("R2_BUCKET_PUBLICO", configuracion.r2_bucket_publico),
            ("R2_BUCKET_PRIVADO", configuracion.r2_bucket_privado),
            ("R2_URL_PUBLICA", configuracion.r2_url_publica),
        )
        if not valor
    ]
    if faltan:
        raise R2SinConfigurar("Con ALMACENAMIENTO=r2 faltan estas variables: " + ", ".join(faltan))


@lru_cache
def cliente() -> Any:
    import boto3
    from botocore.config import Config

    configuracion = obtener_configuracion()
    return boto3.client(
        "s3",
        endpoint_url=_endpoint(),
        aws_access_key_id=configuracion.r2_access_key_id,
        aws_secret_access_key=configuracion.r2_secret_access_key,
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
    )


def bucket(privado: bool) -> str:
    configuracion = obtener_configuracion()
    nombre = configuracion.r2_bucket_privado if privado else configuracion.r2_bucket_publico
    if not nombre:
        raise R2SinConfigurar("Falta el nombre del bucket de R2.")
    return nombre


def subir(clave: str, contenido: bytes, tipo_mime: str | None, privado: bool) -> None:
    extra = {"ContentType": tipo_mime} if tipo_mime else {}
    if not privado:
        # Fotos y portadas tienen nombre único: se pueden guardar en caché mucho tiempo.
        extra["CacheControl"] = "public, max-age=31536000, immutable"
    cliente().put_object(Bucket=bucket(privado), Key=clave, Body=contenido, **extra)


def eliminar(clave: str, privado: bool) -> None:
    cliente().delete_object(Bucket=bucket(privado), Key=clave)


def tamano(clave: str, privado: bool) -> int | None:
    from botocore.exceptions import ClientError

    try:
        cabecera = cliente().head_object(Bucket=bucket(privado), Key=clave)
    except ClientError:
        return None
    return int(cabecera["ContentLength"])


def leer_inicio(clave: str, privado: bool, cantidad: int) -> bytes:
    respuesta = cliente().get_object(Bucket=bucket(privado), Key=clave, Range=f"bytes=0-{cantidad - 1}")
    return respuesta["Body"].read()


def url_publica(clave: str) -> str:
    base = (obtener_configuracion().r2_url_publica or "").rstrip("/")
    return f"{base}/{clave}"


def url_lectura(clave: str, segundos: int, tipo_mime: str | None, disposicion: str) -> str:
    parametros = {"Bucket": bucket(True), "Key": clave, "ResponseContentDisposition": disposicion}
    if tipo_mime:
        parametros["ResponseContentType"] = tipo_mime
    return cliente().generate_presigned_url("get_object", Params=parametros, ExpiresIn=segundos)


def url_subida(clave: str, segundos: int, tipo_mime: str) -> str:
    """URL para que el navegador suba el archivo directo a R2 con un PUT (no pasa por Render)."""
    return cliente().generate_presigned_url(
        "put_object",
        Params={"Bucket": bucket(True), "Key": clave, "ContentType": tipo_mime},
        ExpiresIn=segundos,
    )
