"""Contratos de registro, inicio de sesión y renovación."""

import enum
import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from schemas.usuarios.esquemas_usuarios import ContrasenaSegura, CorreoNormalizado, UsuarioRespuesta


class TipoCuenta(str, enum.Enum):
    """Roles que se pueden elegir al registrarse. Docente se solicita después."""

    ESTUDIANTE = "estudiante"
    PADRE = "padre"


class SolicitudRegistro(BaseModel):
    """Registro público como estudiante o como padre o madre de familia."""

    nombres: str = Field(min_length=1, max_length=120, examples=["Laura"])
    apellidos: str = Field(min_length=1, max_length=120, examples=["Gómez"])
    correo: CorreoNormalizado = Field(examples=["laura@correo.com"])
    contrasena: ContrasenaSegura = Field(examples=["Clave123!"])
    tipo_cuenta: TipoCuenta = Field(
        default=TipoCuenta.ESTUDIANTE, description="`padre` para padres o madres de familia. Toman cursos igual que los estudiantes."
    )


class SolicitudGoogle(BaseModel):
    """Credencial (ID token) que entrega el botón de Google en el navegador."""

    credencial: str = Field(min_length=20, max_length=4096)
    tipo_cuenta: TipoCuenta = Field(
        default=TipoCuenta.ESTUDIANTE, description="Solo se usa si la cuenta todavía no existe."
    )


class SolicitudInicioSesion(BaseModel):
    correo: CorreoNormalizado = Field(examples=["admin@novaclass.com"])
    contrasena: str = Field(min_length=1, max_length=128, examples=["CambiaEsta123"])


class RespuestaSesion(BaseModel):
    """Sesión iniciada. Los tokens también viajan en cookies httpOnly.

    El frontend usa solo las cookies. `token_acceso` se devuelve para poder
    autorizar las pruebas desde Swagger (botón Authorize).
    """

    usuario: UsuarioRespuesta
    token_acceso: str
    tipo_token: str = "bearer"
    expira_en: datetime


class SolicitudRecuperarContrasena(BaseModel):
    correo: CorreoNormalizado = Field(examples=["laura@correo.com"])


class SolicitudRestablecerContrasena(BaseModel):
    token: str = Field(min_length=20, max_length=200, description="Token recibido en el enlace del correo.")
    contrasena: ContrasenaSegura = Field(examples=["NuevaClave123"])


class RespuestaMensaje(BaseModel):
    """Confirmación simple de una operación."""

    mensaje: str


class RespuestaDesafioOtp(BaseModel):
    """Inicio de sesión bloqueado: hay que escribir el código enviado al correo (HTTP 202)."""

    requiere_otp: bool = True
    id_desafio: uuid.UUID = Field(description="Identificador que se envía al verificar o reenviar el código.")
    correo: str = Field(description="Correo enmascarado al que se envió el código.", examples=["la***@correo.com"])
    mensaje: str
    segundos_para_reenviar: int = Field(description="Segundos que faltan para poder pedir otro código.")


class SolicitudVerificarOtp(BaseModel):
    id_desafio: uuid.UUID
    codigo: str = Field(pattern=r"^\d{5}$", description="Código de 5 dígitos recibido por correo.", examples=["04817"])


class RespuestaRegistroPendiente(BaseModel):
    """Registro recibido: falta escribir el código enviado al correo (HTTP 202)."""

    id_registro: uuid.UUID = Field(description="Identificador que se envía al confirmar o reenviar el código.")
    correo: str = Field(description="Correo enmascarado al que se envió el código.", examples=["la***@correo.com"])
    mensaje: str
    segundos_para_reenviar: int


class SolicitudConfirmarRegistro(BaseModel):
    id_registro: uuid.UUID
    codigo: str = Field(pattern=r"^\d{5}$", description="Código de 5 dígitos recibido por correo.", examples=["04817"])


class SolicitudReenviarRegistro(BaseModel):
    id_registro: uuid.UUID


class SolicitudReenviarOtp(BaseModel):
    id_desafio: uuid.UUID


class RespuestaReenvioOtp(BaseModel):
    mensaje: str
    segundos_para_reenviar: int
