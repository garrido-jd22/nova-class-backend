"""Errores de autenticación, autorización y gestión de usuarios."""

from fastapi import status

from exceptions.excepcion_aplicacion import ExcepcionAplicacion


class CredencialesInvalidas(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("CREDENCIALES_INVALIDAS", "Correo o contraseña incorrectos.", status.HTTP_401_UNAUTHORIZED)


class NoAutenticado(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("NO_AUTENTICADO", "Inicia sesión para continuar.", status.HTTP_401_UNAUTHORIZED)


class SesionInvalida(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "SESION_INVALIDA", "Tu sesión expiró. Inicia sesión de nuevo.", status.HTTP_401_UNAUTHORIZED
        )


class UsuarioInactivo(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "USUARIO_INACTIVO", "Tu cuenta está desactivada. Contacta al administrador.", status.HTTP_403_FORBIDDEN
        )


class PermisoDenegado(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("PERMISO_DENEGADO", "No tienes permisos para esta acción.", status.HTTP_403_FORBIDDEN)


class CorreoYaRegistrado(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("CORREO_YA_REGISTRADO", "Ya existe una cuenta con ese correo.", status.HTTP_409_CONFLICT)


class OperacionNoPermitida(ExcepcionAplicacion):
    def __init__(self, mensaje: str) -> None:
        super().__init__("OPERACION_NO_PERMITIDA", mensaje, status.HTTP_409_CONFLICT)


class TokenRecuperacionInvalido(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "TOKEN_RECUPERACION_INVALIDO",
            "El enlace no es válido o ya venció. Solicita uno nuevo.",
            status.HTTP_400_BAD_REQUEST,
        )


class CodigoOtpInvalido(ExcepcionAplicacion):
    def __init__(self, intentos_restantes: int) -> None:
        super().__init__(
            "CODIGO_OTP_INVALIDO",
            "El código no es correcto.",
            status.HTTP_400_BAD_REQUEST,
            {"intentos_restantes": intentos_restantes},
        )


class CodigoOtpVencido(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "CODIGO_OTP_VENCIDO",
            "El código venció o ya no es válido. Pide uno nuevo.",
            status.HTTP_400_BAD_REQUEST,
        )


class DesafioOtpInvalido(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "DESAFIO_OTP_INVALIDO",
            "La verificación ya no está activa. Inicia sesión de nuevo.",
            status.HTTP_400_BAD_REQUEST,
        )


class RegistroPendienteInvalido(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "REGISTRO_PENDIENTE_INVALIDO",
            "Este registro ya no está activo. Vuelve a llenar el formulario.",
            status.HTTP_400_BAD_REQUEST,
        )


class DemasiadasSolicitudes(ExcepcionAplicacion):
    def __init__(self, segundos: int) -> None:
        minutos = max(1, round(segundos / 60))
        mensaje = (
            f"Espera {segundos} segundos para pedir otro código."
            if segundos < 120
            else f"Pediste demasiados códigos. Intenta de nuevo en {minutos} minutos."
        )
        super().__init__(
            "DEMASIADAS_SOLICITUDES", mensaje, status.HTTP_429_TOO_MANY_REQUESTS, {"segundos_espera": segundos}
        )


class GoogleNoConfigurado(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "GOOGLE_NO_CONFIGURADO",
            "El inicio de sesión con Google no está disponible por ahora.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class CredencialGoogleInvalida(ExcepcionAplicacion):
    def __init__(self, mensaje: str = "No pudimos validar tu cuenta de Google. Intenta de nuevo.") -> None:
        super().__init__("GOOGLE_INVALIDO", mensaje, status.HTTP_401_UNAUTHORIZED)
