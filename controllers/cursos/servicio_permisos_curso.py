"""Reglas de acceso a un curso desde el constructor."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_cursos import CursoSinPermiso
from models.autenticacion.usuario import RolUsuario, Usuario
from models.cursos.co_docente_curso import CoDocenteCurso
from models.cursos.curso import Curso
from schemas.cursos.esquemas_cursos import RolEnCurso


def rol_en_curso(sesion_bd: Session, curso: Curso, usuario: Usuario) -> RolEnCurso | None:
    """Rol del usuario dentro del curso, o `None` si no puede editarlo."""
    if curso.propietario_id == usuario.id:
        return RolEnCurso.PROPIETARIO
    es_co_docente = sesion_bd.scalar(
        select(CoDocenteCurso.usuario_id).where(
            CoDocenteCurso.curso_id == curso.id, CoDocenteCurso.usuario_id == usuario.id
        )
    )
    if es_co_docente is not None and usuario.rol in {RolUsuario.DOCENTE, RolUsuario.ADMINISTRADOR}:
        return RolEnCurso.CO_DOCENTE
    if usuario.rol == RolUsuario.ADMINISTRADOR:
        return RolEnCurso.ADMINISTRADOR
    return None


def obtener_curso_editable(sesion_bd: Session, curso_id: uuid.UUID, usuario: Usuario) -> tuple[Curso, RolEnCurso]:
    """Curso que el usuario puede editar (propietario, co-docente o administrador)."""
    curso = sesion_bd.get(Curso, curso_id)
    if curso is None:
        raise RecursoNoEncontrado("curso")
    rol = rol_en_curso(sesion_bd, curso, usuario)
    if rol is None:
        raise CursoSinPermiso()
    return curso, rol


def exigir_propietario_o_admin(rol: RolEnCurso) -> None:
    """Borrar el curso y gestionar co-docentes no lo puede hacer un co-docente."""
    if rol == RolEnCurso.CO_DOCENTE:
        raise CursoSinPermiso("Solo el propietario del curso puede hacer esto.")
