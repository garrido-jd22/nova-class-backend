"""Contenido de cada correo de la plataforma. Todos usan la plantilla `aviso.html`."""

from config import obtener_configuracion
from controllers.correo.servicio_correo import MensajeCorreo
from controllers.correo.servicio_plantillas_correo import renderizar_plantilla


def _url(ruta: str) -> str:
    return f"{obtener_configuracion().url_frontend_limpia}{ruta}"


def _mensaje(
    destinatario: str,
    nombre: str,
    asunto: str,
    titulo: str,
    parrafos: list[str],
    boton: tuple[str, str] | None = None,
    nota: str | None = None,
    codigo: str | None = None,
) -> MensajeCorreo:
    boton_texto, boton_url = boton if boton else (None, None)
    html = renderizar_plantilla(
        "aviso.html",
        asunto=asunto,
        titulo=titulo,
        nombre=nombre,
        parrafos=parrafos,
        boton_texto=boton_texto,
        boton_url=boton_url,
        nota=nota,
        codigo=codigo,
    )
    lineas = [f"Hola {nombre},", "", *parrafos]
    if codigo:
        lineas += ["", f"Código: {codigo}"]
    if boton_url:
        lineas += ["", f"{boton_texto}: {boton_url}"]
    if nota:
        lineas += ["", nota]
    lineas += ["", "Equipo NovaClass"]
    return MensajeCorreo(destinatario=destinatario, asunto=asunto, html=html, texto="\n".join(lineas))


def correo_recuperar_contrasena(destinatario: str, nombre: str, token: str, minutos: int) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre,
        asunto="Restablece tu contraseña de NovaClass",
        titulo="Restablece tu contraseña",
        parrafos=[
            "Recibimos una solicitud para restablecer la contraseña de tu cuenta.",
            f"El enlace vence en {minutos} minutos y solo puede usarse una vez.",
        ],
        boton=("Crear una contraseña nueva", _url(f"/restablecer-contrasena?token={token}")),
        nota="Si no lo solicitaste, ignora este mensaje: tu contraseña no cambiará.",
    )


def correo_contrasena_cambiada(destinatario: str, nombre: str) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre,
        asunto="Tu contraseña de NovaClass cambió",
        titulo="Tu contraseña cambió",
        parrafos=[
            "La contraseña de tu cuenta se cambió correctamente y cerramos las sesiones abiertas.",
            "Ya puedes iniciar sesión con la contraseña nueva.",
        ],
        boton=("Iniciar sesión", _url("/iniciar-sesion")),
        nota="Si no fuiste tú, restablece tu contraseña de inmediato y avisa al administrador.",
    )


def correo_nueva_solicitud_docente(destinatario: str, nombre_admin: str, solicitante: str) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre_admin,
        asunto="Nueva solicitud para ser docente",
        titulo="Hay una solicitud pendiente",
        parrafos=[f"{solicitante} solicitó el rol de docente en NovaClass."],
        boton=("Revisar solicitudes", _url("/admin/solicitudes")),
    )


def correo_solicitud_docente_resuelta(
    destinatario: str, nombre: str, aprobada: bool, respuesta: str | None
) -> MensajeCorreo:
    if aprobada:
        parrafos = [
            "Tu solicitud para ser docente fue aprobada.",
            "Ya puedes crear tus propios cursos. Si tienes la sesión abierta, vuelve a ingresar para ver las opciones nuevas.",
        ]
        boton = ("Crear mi primer curso", _url("/docente/cursos"))
    else:
        parrafos = ["Tu solicitud para ser docente no fue aprobada por ahora."]
        boton = ("Ir a mi panel", _url("/panel"))
    if respuesta:
        parrafos.append(f"Comentario del administrador: {respuesta}")
    return _mensaje(
        destinatario,
        nombre,
        asunto="Tu solicitud para ser docente fue aprobada" if aprobada else "Respuesta a tu solicitud para ser docente",
        titulo="¡Ya eres docente!" if aprobada else "Revisamos tu solicitud",
        parrafos=parrafos,
        boton=boton,
    )


def correo_co_docente_agregado(
    destinatario: str, nombre: str, titulo_curso: str, propietario: str, curso_id: str
) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre,
        asunto=f"Ahora eres co-docente de «{titulo_curso}»",
        titulo="Te agregaron como co-docente",
        parrafos=[f"{propietario} te agregó como co-docente del curso «{titulo_curso}». Ya puedes editar su contenido."],
        boton=("Abrir el curso", _url(f"/docente/cursos/{curso_id}")),
    )


def correo_codigo_desbloqueo(destinatario: str, nombre: str, codigo: str, minutos: int) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre,
        asunto=f"{codigo} es tu código de NovaClass",
        titulo="Confirma que eres tú",
        parrafos=[
            "Detectamos varios intentos fallidos de inicio de sesión en tu cuenta, así que la bloqueamos por seguridad.",
            f"Escribe este código en NovaClass para desbloquearla. Vence en {minutos} minutos.",
        ],
        codigo=codigo,
        nota="Si no fuiste tú, te recomendamos cambiar tu contraseña después de entrar.",
    )


def correo_verificar_registro(destinatario: str, nombre: str, codigo: str, minutos: int) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre,
        asunto=f"{codigo} es tu código para crear tu cuenta en NovaClass",
        titulo="Confirma tu correo",
        parrafos=[
            "Recibimos una solicitud para crear una cuenta en NovaClass con este correo.",
            f"Escribe este código para terminar el registro. Vence en {minutos} minutos.",
        ],
        codigo=codigo,
        nota="Si no fuiste tú, ignora este mensaje: la cuenta no se creará.",
    )


def correo_certificado_emitido(destinatario: str, nombre: str, curso: str, codigo: str) -> MensajeCorreo:
    return _mensaje(
        destinatario,
        nombre,
        asunto=f"Tu certificado de «{curso}»",
        titulo="¡Felicitaciones, aprobaste el curso!",
        parrafos=[
            f"Completaste «{curso}» en NovaClass y ya tienes tu certificado.",
            "Puedes descargarlo en PDF o compartir el enlace: cualquiera puede verificarlo con su código.",
        ],
        boton=("Ver mi certificado", _url(f"/certificados/{codigo}")),
        nota=f"Código de verificación: {codigo}",
    )
