"""Perfil de cada persona: datos, trayectoria, redes e imágenes.

Los perfiles de docentes y administradores son visibles para cualquier usuario con sesión;
el de un estudiante solo lo ven él mismo y los administradores.
"""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from controllers.cursos.servicio_catalogo import filtros_visibilidad, tarjeta_catalogo
from controllers.cursos.servicio_cursos import contar_contenido
from controllers.perfiles import servicio_almacenamiento
from controllers.perfiles.servicio_imagenes import FOTO, TipoImagen, procesar_imagen
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from models.autenticacion.usuario import RolUsuario, Usuario
from models.cursos.curso import Curso
from models.perfiles.datos_perfil import (
    CertificacionUsuario,
    ExperienciaUsuario,
    FormacionUsuario,
    RedSocialUsuario,
)
from schemas.cursos.esquemas_cursos import CursoCatalogo
from schemas.perfiles.esquemas_perfiles import MiPerfil, PerfilPublico, SolicitudActualizarPerfil

logger = logging.getLogger("novaclass.perfiles")

ROLES_CON_PERFIL_PUBLICO = {RolUsuario.DOCENTE, RolUsuario.ADMINISTRADOR}


def _cargar(sesion_bd: Session, usuario_id: uuid.UUID) -> Usuario | None:
    return sesion_bd.scalar(
        select(Usuario)
        .options(
            selectinload(Usuario.formacion),
            selectinload(Usuario.certificaciones),
            selectinload(Usuario.experiencia),
            selectinload(Usuario.redes),
        )
        .where(Usuario.id == usuario_id)
        .execution_options(populate_existing=True)
    )


def _cursos_visibles(sesion_bd: Session, propietario: Usuario, lector: Usuario) -> list[CursoCatalogo]:
    cursos = sesion_bd.scalars(
        select(Curso)
        .options(selectinload(Curso.propietario))
        .where(Curso.propietario_id == propietario.id, *filtros_visibilidad(lector))
        .order_by(Curso.publicado_en.desc())
    ).all()
    conteos = contar_contenido(sesion_bd, [curso.id for curso in cursos], solo_modulos_con_lecciones=True)
    return [CursoCatalogo(**tarjeta_catalogo(curso, conteos)) for curso in cursos]


def consultar_mi_perfil(sesion_bd: Session, usuario: Usuario) -> MiPerfil:
    perfil = _cargar(sesion_bd, usuario.id)
    return MiPerfil.model_validate(perfil).model_copy(update={"cursos": _cursos_visibles(sesion_bd, perfil, perfil)})


def consultar_perfil_publico(sesion_bd: Session, lector: Usuario, usuario_id: uuid.UUID) -> PerfilPublico:
    perfil = _cargar(sesion_bd, usuario_id)
    visible = perfil is not None and perfil.activo and (
        perfil.rol in ROLES_CON_PERFIL_PUBLICO or perfil.id == lector.id or lector.rol == RolUsuario.ADMINISTRADOR
    )
    if not visible:
        raise RecursoNoEncontrado("perfil")
    return PerfilPublico.model_validate(perfil).model_copy(
        update={"cursos": _cursos_visibles(sesion_bd, perfil, lector)}
    )


def actualizar_perfil(sesion_bd: Session, usuario: Usuario, datos: SolicitudActualizarPerfil) -> MiPerfil:
    perfil = _cargar(sesion_bd, usuario.id)
    perfil.nombres = datos.nombres
    perfil.apellidos = datos.apellidos
    perfil.titular = datos.titular
    perfil.descripcion = datos.descripcion
    perfil.anios_experiencia = datos.anios_experiencia
    perfil.formacion = [
        FormacionUsuario(titulo=item.titulo, institucion=item.institucion, anio=item.anio, orden=indice)
        for indice, item in enumerate(datos.formacion)
    ]
    perfil.certificaciones = [
        CertificacionUsuario(nombre=item.nombre, entidad=item.entidad, anio=item.anio, url=item.url, orden=indice)
        for indice, item in enumerate(datos.certificaciones)
    ]
    perfil.experiencia = [
        ExperienciaUsuario(
            cargo=item.cargo,
            institucion=item.institucion,
            anio_inicio=item.anio_inicio,
            anio_fin=item.anio_fin,
            descripcion=item.descripcion.strip(),
            orden=indice,
        )
        for indice, item in enumerate(datos.experiencia)
    ]
    # Las redes llevan restricción única (usuario, red): se borran antes de insertar las nuevas.
    perfil.redes = []
    sesion_bd.flush()
    perfil.redes = [RedSocialUsuario(red=item.red, url=item.url) for item in datos.redes]
    sesion_bd.commit()
    logger.info("Perfil actualizado usuario_id=%s", usuario.id)
    return consultar_mi_perfil(sesion_bd, usuario)


def cambiar_imagen(sesion_bd: Session, usuario: Usuario, contenido: bytes, tipo: TipoImagen) -> MiPerfil:
    """Guarda la nueva foto o portada y borra la anterior."""
    webp = procesar_imagen(contenido, tipo)
    ruta = servicio_almacenamiento.guardar(webp, tipo.carpeta, "webp", tipo_mime="image/webp")
    campo = "foto_ruta" if tipo is FOTO else "portada_ruta"
    anterior = getattr(usuario, campo)
    setattr(usuario, campo, ruta)
    sesion_bd.commit()
    servicio_almacenamiento.eliminar(anterior)
    logger.info("Imagen de perfil actualizada usuario_id=%s campo=%s", usuario.id, campo)
    return consultar_mi_perfil(sesion_bd, usuario)


def quitar_imagen(sesion_bd: Session, usuario: Usuario, tipo: TipoImagen) -> MiPerfil:
    campo = "foto_ruta" if tipo is FOTO else "portada_ruta"
    anterior = getattr(usuario, campo)
    setattr(usuario, campo, None)
    sesion_bd.commit()
    servicio_almacenamiento.eliminar(anterior)
    return consultar_mi_perfil(sesion_bd, usuario)
