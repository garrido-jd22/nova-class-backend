"""Fábricas de dependencias para autorizar por rol."""

from collections.abc import Callable

from fastapi import Depends

from dependencies.autenticacion_jwt import obtener_usuario_actual
from exceptions.excepciones_autenticacion import PermisoDenegado
from models.autenticacion.usuario import RolUsuario, Usuario


def requerir_roles(*roles_permitidos: RolUsuario) -> Callable[..., Usuario]:
    """Crea una dependencia que solo deja pasar a los roles indicados."""

    def validar_rol(usuario: Usuario = Depends(obtener_usuario_actual)) -> Usuario:
        if usuario.rol not in roles_permitidos:
            raise PermisoDenegado()
        return usuario

    return validar_rol


requerir_administrador = requerir_roles(RolUsuario.ADMINISTRADOR)
requerir_docente = requerir_roles(RolUsuario.ADMINISTRADOR, RolUsuario.DOCENTE)
