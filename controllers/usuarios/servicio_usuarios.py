"""Gestión de usuarios por parte del administrador."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from controllers.autenticacion.controlador_autenticacion import correo_registrado
from controllers.autenticacion.servicio_contrasena import generar_hash
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_autenticacion import CorreoYaRegistrado, OperacionNoPermitida
from models.autenticacion.usuario import RolUsuario, Usuario
from schemas.usuarios.esquemas_usuarios import SolicitudActualizarUsuario, SolicitudCrearUsuario


def listar_usuarios(
    sesion_bd: Session, pagina: int, tamano_pagina: int, rol: RolUsuario | None, busqueda: str | None
) -> dict:
    filtros = []
    if rol is not None:
        filtros.append(Usuario.rol == rol)
    if busqueda:
        patron = f"%{busqueda.strip().lower()}%"
        filtros.append(
            or_(
                func.lower(Usuario.correo).like(patron),
                func.lower(Usuario.nombres).like(patron),
                func.lower(Usuario.apellidos).like(patron),
            )
        )

    total = sesion_bd.scalar(select(func.count()).select_from(Usuario).where(*filtros))
    elementos = sesion_bd.scalars(
        select(Usuario)
        .where(*filtros)
        .order_by(Usuario.fecha_creacion.desc())
        .offset((pagina - 1) * tamano_pagina)
        .limit(tamano_pagina)
    ).all()
    return {"elementos": elementos, "total": total, "pagina": pagina, "tamano_pagina": tamano_pagina}


def obtener_usuario(sesion_bd: Session, usuario_id: uuid.UUID) -> Usuario:
    usuario = sesion_bd.get(Usuario, usuario_id)
    if usuario is None:
        raise RecursoNoEncontrado("usuario")
    return usuario


def crear_usuario(sesion_bd: Session, datos: SolicitudCrearUsuario) -> Usuario:
    if correo_registrado(sesion_bd, datos.correo):
        raise CorreoYaRegistrado()
    usuario = Usuario(
        correo=datos.correo,
        nombres=datos.nombres.strip(),
        apellidos=datos.apellidos.strip(),
        contrasena_hash=generar_hash(datos.contrasena),
        rol=datos.rol,
    )
    sesion_bd.add(usuario)
    sesion_bd.commit()
    return usuario


def actualizar_usuario(
    sesion_bd: Session, administrador: Usuario, usuario_id: uuid.UUID, datos: SolicitudActualizarUsuario
) -> Usuario:
    usuario = obtener_usuario(sesion_bd, usuario_id)
    cambios = datos.model_dump(exclude_unset=True, exclude_none=True)

    # Evita que el administrador se quede fuera de la plataforma por error.
    if usuario.id == administrador.id:
        if cambios.get("activo") is False:
            raise OperacionNoPermitida("No puedes desactivar tu propia cuenta.")
        if "rol" in cambios and cambios["rol"] != RolUsuario.ADMINISTRADOR:
            raise OperacionNoPermitida("No puedes quitarte el rol de administrador.")

    for campo, valor in cambios.items():
        setattr(usuario, campo, valor.strip() if isinstance(valor, str) else valor)
    sesion_bd.commit()
    return usuario
