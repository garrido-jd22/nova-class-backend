"""Endpoints públicos de autenticación. La sesión viaja en cookies httpOnly."""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from controllers.autenticacion.controlador_autenticacion import (
    cerrar_sesion,
    iniciar_sesion,
    iniciar_sesion_tras_otp,
    renovar_sesion,
)
from controllers.autenticacion.servicio_cookies import (
    COOKIE_REFRESCO,
    establecer_cookies_sesion,
    limpiar_cookies_sesion,
)
from controllers.autenticacion.servicio_google import iniciar_con_google
from controllers.autenticacion.servicio_otp import (
    SEGUNDOS_ENTRE_REENVIOS,
    enmascarar_correo,
    reenviar_codigo,
    verificar_codigo,
)
from controllers.autenticacion.servicio_registro import (
    confirmar_registro,
    iniciar_registro,
    reenviar_codigo_registro,
)
from controllers.autenticacion.servicio_recuperacion import restablecer_contrasena, solicitar_recuperacion
from controllers.autenticacion.servicio_tokens import TokensSesion
from controllers.correo.servicio_correo import enviar_correo
from database.database import get_db
from exceptions.excepciones_autenticacion import SesionInvalida
from models.autenticacion.usuario import Usuario
from schemas.autenticacion.esquemas_autenticacion import (
    RespuestaRegistroPendiente,
    SolicitudConfirmarRegistro,
    SolicitudGoogle,
    SolicitudReenviarRegistro,
    RespuestaDesafioOtp,
    RespuestaMensaje,
    RespuestaReenvioOtp,
    RespuestaSesion,
    SolicitudInicioSesion,
    SolicitudReenviarOtp,
    SolicitudRecuperarContrasena,
    SolicitudRegistro,
    SolicitudRestablecerContrasena,
    SolicitudVerificarOtp,
)
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.usuarios.esquemas_usuarios import UsuarioRespuesta
from utils.fechas import ahora_utc, asegurar_utc

logger = logging.getLogger("novaclass.autenticacion")
router = APIRouter()


def _responder_sesion(respuesta_http: Response, usuario: Usuario, tokens: TokensSesion) -> RespuestaSesion:
    establecer_cookies_sesion(respuesta_http, tokens)
    return RespuestaSesion(
        usuario=UsuarioRespuesta.model_validate(usuario),
        token_acceso=tokens.acceso,
        expira_en=tokens.acceso_expira_en,
    )


@router.post(
    "/registro",
    response_model=RespuestaRegistroPendiente,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Iniciar el registro de una cuenta",
    description=(
        "Paso 1 del registro público (estudiante o padre). Valida los datos y envía un código de 5 dígitos "
        "al correo. La cuenta **no se crea** hasta confirmar el código en `/registro/confirmar`, así solo "
        "se aceptan correos que existen. La contraseña necesita 8 caracteres, mayúsculas, minúsculas, "
        "números y un carácter especial."
    ),
    operation_id="iniciar_registro",
    responses=respuestas_error(409, 422, 429, 503),
)
def ruta_registro(datos: SolicitudRegistro, tareas: BackgroundTasks, sesion_bd: Session = Depends(get_db)):
    resultado = iniciar_registro(sesion_bd, datos)
    tareas.add_task(enviar_correo, resultado.correo)
    return RespuestaRegistroPendiente(
        id_registro=resultado.registro.id,
        correo=enmascarar_correo(resultado.registro.correo),
        mensaje="Te enviamos un código a tu correo para confirmar que es tuyo.",
        segundos_para_reenviar=SEGUNDOS_ENTRE_REENVIOS,
    )


@router.post(
    "/registro/confirmar",
    response_model=RespuestaSesion,
    status_code=status.HTTP_201_CREATED,
    summary="Confirmar el correo y crear la cuenta",
    description="Paso 2: valida el código (vence en 5 minutos, 5 intentos), crea la cuenta e inicia la sesión.",
    operation_id="confirmar_registro",
    responses=respuestas_error(400, 409, 422, 503),
)
def ruta_confirmar_registro(
    datos: SolicitudConfirmarRegistro, respuesta_http: Response, sesion_bd: Session = Depends(get_db)
):
    usuario, tokens = confirmar_registro(sesion_bd, datos.id_registro, datos.codigo)
    return _responder_sesion(respuesta_http, usuario, tokens)


@router.post(
    "/registro/reenviar",
    response_model=RespuestaReenvioOtp,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enviar otro código de registro",
    description="Invalida el código anterior. Hay que esperar 60 segundos entre envíos y hay un máximo de 3 por hora.",
    operation_id="reenviar_codigo_registro",
    responses=respuestas_error(400, 422, 429, 503),
)
def ruta_reenviar_registro(datos: SolicitudReenviarRegistro, tareas: BackgroundTasks, sesion_bd: Session = Depends(get_db)):
    tareas.add_task(enviar_correo, reenviar_codigo_registro(sesion_bd, datos.id_registro))
    return RespuestaReenvioOtp(mensaje="Te enviamos un código nuevo.", segundos_para_reenviar=SEGUNDOS_ENTRE_REENVIOS)


@router.post(
    "/google",
    response_model=RespuestaSesion,
    summary="Iniciar sesión o registrarse con Google",
    description=(
        "Recibe el ID token del botón de Google (Google Identity Services), lo verifica con Google y crea la "
        "sesión en cookies httpOnly. Si no existe una cuenta con ese correo, la crea con `tipo_cuenta` "
        "(estudiante por defecto); si existe, la vincula a Google. Requiere `GOOGLE_CLIENT_ID`."
    ),
    operation_id="iniciar_sesion_google",
    responses=respuestas_error(401, 403, 422, 503),
)
def ruta_google(datos: SolicitudGoogle, respuesta_http: Response, sesion_bd: Session = Depends(get_db)):
    usuario, tokens, _ = iniciar_con_google(sesion_bd, datos)
    return _responder_sesion(respuesta_http, usuario, tokens)


@router.post(
    "/iniciar-sesion",
    response_model=RespuestaSesion,
    summary="Iniciar sesión con correo y contraseña",
    description=(
        "Crea una sesión y guarda los tokens en cookies httpOnly (`nc_acceso` y `nc_refresco`).\n\n"
        "Tras **5 contraseñas incorrectas** la cuenta se bloquea y se envía un código de 5 dígitos al correo. "
        "Mientras siga bloqueada, esta ruta responde **202** con `RespuestaDesafioOtp` y hay que usar "
        "`/otp/verificar`."
    ),
    operation_id="iniciar_sesion",
    responses={
        202: {"model": RespuestaDesafioOtp, "description": "Cuenta bloqueada: se requiere el código del correo."},
        **respuestas_error(401, 403, 422, 429, 503),
    },
)
def ruta_iniciar_sesion(
    datos: SolicitudInicioSesion,
    respuesta_http: Response,
    tareas: BackgroundTasks,
    sesion_bd: Session = Depends(get_db),
):
    resultado = iniciar_sesion(sesion_bd, datos)
    if resultado.correo_por_enviar is not None:
        tareas.add_task(enviar_correo, resultado.correo_por_enviar)
    if resultado.desafio is not None:
        ultimo = resultado.desafio.ultimo_envio_en
        espera = SEGUNDOS_ENTRE_REENVIOS
        if ultimo is not None:
            espera = max(0, SEGUNDOS_ENTRE_REENVIOS - int((ahora_utc() - asegurar_utc(ultimo)).total_seconds()))
        cuerpo = RespuestaDesafioOtp(
            id_desafio=resultado.desafio.id,
            correo=enmascarar_correo(resultado.usuario.correo),
            mensaje="Por seguridad bloqueamos el inicio de sesión. Escribe el código que enviamos a tu correo.",
            segundos_para_reenviar=espera,
        )
        return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content=cuerpo.model_dump(mode="json"), background=tareas)
    return _responder_sesion(respuesta_http, resultado.usuario, resultado.tokens)


@router.post(
    "/otp/verificar",
    response_model=RespuestaSesion,
    summary="Verificar el código enviado al correo",
    description="Desbloquea la cuenta e inicia la sesión. El código vence en 5 minutos y admite 5 intentos.",
    operation_id="verificar_otp",
    responses=respuestas_error(400, 422, 503),
)
def ruta_verificar_otp(datos: SolicitudVerificarOtp, respuesta_http: Response, sesion_bd: Session = Depends(get_db)):
    usuario = verificar_codigo(sesion_bd, datos.id_desafio, datos.codigo)
    tokens = iniciar_sesion_tras_otp(sesion_bd, usuario)
    return _responder_sesion(respuesta_http, usuario, tokens)


@router.post(
    "/otp/reenviar",
    response_model=RespuestaReenvioOtp,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enviar un código nuevo",
    description="Invalida el código anterior. Hay que esperar 60 segundos entre envíos y hay un máximo de 3 por hora.",
    operation_id="reenviar_otp",
    responses=respuestas_error(400, 422, 429, 503),
)
def ruta_reenviar_otp(datos: SolicitudReenviarOtp, tareas: BackgroundTasks, sesion_bd: Session = Depends(get_db)):
    tareas.add_task(enviar_correo, reenviar_codigo(sesion_bd, datos.id_desafio))
    return RespuestaReenvioOtp(mensaje="Te enviamos un código nuevo.", segundos_para_reenviar=SEGUNDOS_ENTRE_REENVIOS)


@router.post(
    "/renovar",
    response_model=RespuestaSesion,
    summary="Renovar la sesión",
    description="Usa la cookie `nc_refresco` para emitir tokens nuevos. El token de refresco usado queda revocado.",
    operation_id="renovar_sesion",
    responses=respuestas_error(401, 403, 503),
)
def ruta_renovar(request: Request, respuesta_http: Response, sesion_bd: Session = Depends(get_db)):
    refresco = request.cookies.get(COOKIE_REFRESCO)
    if not refresco:
        raise SesionInvalida()
    usuario, tokens = renovar_sesion(sesion_bd, refresco)
    return _responder_sesion(respuesta_http, usuario, tokens)


@router.post(
    "/cerrar-sesion",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cerrar la sesión",
    description="Revoca la sesión de este dispositivo y borra las cookies.",
    operation_id="cerrar_sesion",
    responses=respuestas_error(503),
)
def ruta_cerrar_sesion(request: Request, sesion_bd: Session = Depends(get_db)):
    try:
        cerrar_sesion(sesion_bd, request.cookies.get(COOKIE_REFRESCO))
    except SQLAlchemyError:
        # Aunque no se pueda revocar en la base, las cookies se borran: la persona sale igual.
        sesion_bd.rollback()
        logger.exception("No se pudo revocar la sesión al cerrar sesión")
    respuesta = Response(status_code=status.HTTP_204_NO_CONTENT)
    limpiar_cookies_sesion(respuesta)
    return respuesta


@router.post(
    "/recuperar-contrasena",
    response_model=RespuestaMensaje,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Solicitar el enlace para restablecer la contraseña",
    description="Envía un correo con un enlace de un solo uso. La respuesta es la misma aunque el correo "
    "no esté registrado, para no revelar qué cuentas existen.",
    operation_id="recuperar_contrasena",
    responses=respuestas_error(422, 503),
)
def ruta_recuperar_contrasena(
    datos: SolicitudRecuperarContrasena, tareas: BackgroundTasks, sesion_bd: Session = Depends(get_db)
):
    mensaje = solicitar_recuperacion(sesion_bd, datos.correo)
    if mensaje is not None:
        tareas.add_task(enviar_correo, mensaje)
    return RespuestaMensaje(mensaje="Si el correo está registrado, te enviamos un enlace para restablecer la contraseña.")


@router.post(
    "/restablecer-contrasena",
    response_model=RespuestaMensaje,
    summary="Restablecer la contraseña con el token del correo",
    description="Cambia la contraseña, invalida el enlace y cierra todas las sesiones abiertas de la cuenta.",
    operation_id="restablecer_contrasena",
    responses=respuestas_error(400, 422, 503),
)
def ruta_restablecer_contrasena(
    datos: SolicitudRestablecerContrasena, tareas: BackgroundTasks, sesion_bd: Session = Depends(get_db)
):
    tareas.add_task(enviar_correo, restablecer_contrasena(sesion_bd, datos.token, datos.contrasena))
    return RespuestaMensaje(mensaje="Tu contraseña se actualizó. Ya puedes iniciar sesión.")
