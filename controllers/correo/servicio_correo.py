"""Envío SMTP de correos (mismo enfoque que notify-service: aiosmtplib y un reintento).

Sin SMTP configurado, el correo no se envía: en entorno local se escribe en el log para poder
probar los flujos (por ejemplo, copiar el enlace de recuperación de contraseña).
"""

import logging
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr

import aiosmtplib
from aiosmtplib.errors import SMTPConnectError, SMTPServerDisconnected, SMTPTimeoutError

from config import obtener_configuracion

logger = logging.getLogger("novaclass.correo")

ERRORES_TRANSITORIOS = (OSError, TimeoutError, SMTPConnectError, SMTPServerDisconnected, SMTPTimeoutError)


@dataclass(frozen=True)
class MensajeCorreo:
    destinatario: str
    asunto: str
    html: str
    texto: str


def ocultar_correo(correo: str) -> str:
    """Reduce el correo a una referencia útil sin registrar el dato completo."""
    usuario, separador, dominio = correo.partition("@")
    return f"{usuario[:1]}***@{dominio}" if separador else "***"


def _construir(mensaje: MensajeCorreo) -> EmailMessage:
    configuracion = obtener_configuracion()
    correo = EmailMessage()
    correo["From"] = formataddr((configuracion.smtp_nombre_remitente, configuracion.smtp_remitente))
    correo["To"] = mensaje.destinatario
    correo["Subject"] = mensaje.asunto
    correo.set_content(mensaje.texto)
    correo.add_alternative(mensaje.html, subtype="html")
    return correo


async def enviar_correo(mensaje: MensajeCorreo) -> bool:
    """Envía el correo y devuelve si fue entregado al servidor SMTP.

    Pensado para ejecutarse en segundo plano (`BackgroundTasks`): nunca lanza excepciones,
    los fallos quedan en el log.
    """
    configuracion = obtener_configuracion()
    destino = ocultar_correo(mensaje.destinatario)

    if not configuracion.smtp_configurado:
        if configuracion.es_produccion:
            logger.error("SMTP sin configurar: correo no enviado destinatario=%s", destino)
        else:
            logger.warning(
                "SMTP sin configurar: correo no enviado (modo local)\nPara: %s\nAsunto: %s\n\n%s",
                mensaje.destinatario,
                mensaje.asunto,
                mensaje.texto,
            )
        return False

    modo = configuracion.smtp_modo_seguridad.strip().lower()
    inicio = time.perf_counter()
    for intento in range(2):
        try:
            await aiosmtplib.send(
                _construir(mensaje),
                hostname=configuracion.smtp_servidor,
                port=configuracion.smtp_puerto,
                use_tls=modo == "tls",
                start_tls=modo == "starttls",
                username=configuracion.smtp_usuario,
                password=configuracion.smtp_contrasena,
                recipients=[mensaje.destinatario],
                timeout=configuracion.smtp_tiempo_espera,
            )
            logger.info(
                "Correo enviado destinatario=%s duracion_ms=%.1f", destino, (time.perf_counter() - inicio) * 1000
            )
            return True
        except ERRORES_TRANSITORIOS as error:
            if intento == 0:
                continue
            logger.warning("Fallo transitorio enviando correo destinatario=%s tipo=%s", destino, type(error).__name__)
        except Exception as error:
            logger.warning("Fallo SMTP enviando correo destinatario=%s tipo=%s", destino, type(error).__name__)
            break
    return False
