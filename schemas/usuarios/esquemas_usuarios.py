"""Contratos de usuario: respuesta pública y operaciones del administrador."""

import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from models.autenticacion.usuario import RolUsuario

LONGITUD_MINIMA_CONTRASENA = 8


def validar_contrasena_segura(valor: str) -> str:
    """Exige al menos 8 caracteres, mayúscula, minúscula, número y carácter especial."""
    if (
        len(valor) < LONGITUD_MINIMA_CONTRASENA
        or not re.search(r"[a-záéíóúñ]", valor)
        or not re.search(r"[A-ZÁÉÍÓÚÑ]", valor)
        or not re.search(r"\d", valor)
        or not re.search(r"[^\w\s]|_", valor)
    ):
        raise ValueError(
            "La contraseña debe tener al menos 8 caracteres, con mayúsculas, minúsculas, números y un carácter especial."
        )
    return valor


def normalizar_correo(valor: str) -> str:
    return str(valor).strip().lower()


CorreoNormalizado = Annotated[EmailStr, AfterValidator(normalizar_correo)]
ContrasenaSegura = Annotated[str, Field(max_length=128), AfterValidator(validar_contrasena_segura)]


class UsuarioRespuesta(BaseModel):
    """Datos públicos de una cuenta. Nunca incluye el hash de la contraseña."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    correo: EmailStr
    nombres: str
    apellidos: str
    nombre_completo: str
    rol: RolUsuario
    activo: bool
    ultimo_acceso: datetime | None
    fecha_creacion: datetime
    foto_url: str | None = None


class UsuarioResumen(BaseModel):
    """Datos mínimos de una persona para mostrarla dentro de otros recursos."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    correo: EmailStr
    nombre_completo: str
    rol: RolUsuario
    foto_url: str | None = None


class SolicitudCrearUsuario(BaseModel):
    """Cuenta creada por el administrador con cualquier rol."""

    correo: CorreoNormalizado = Field(examples=["docente@novaclass.com"])
    nombres: str = Field(min_length=1, max_length=120, examples=["Ana"])
    apellidos: str = Field(default="", max_length=120, examples=["Pérez"])
    contrasena: ContrasenaSegura = Field(examples=["Clave1234"])
    rol: RolUsuario = Field(default=RolUsuario.ESTUDIANTE)


class SolicitudActualizarUsuario(BaseModel):
    """Cambios parciales: solo se aplican los campos enviados."""

    nombres: str | None = Field(default=None, min_length=1, max_length=120)
    apellidos: str | None = Field(default=None, max_length=120)
    rol: RolUsuario | None = None
    activo: bool | None = None


class RespuestaListaUsuarios(BaseModel):
    """Página de usuarios."""

    elementos: list[UsuarioRespuesta]
    total: int = Field(description="Total de usuarios que cumplen el filtro.")
    pagina: int
    tamano_pagina: int
