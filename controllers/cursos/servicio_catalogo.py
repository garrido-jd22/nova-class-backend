"""Catálogo: cursos publicados visibles según el rol de quien consulta."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from controllers.cursos.servicio_cursos import contar_contenido
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from models.autenticacion.usuario import RolUsuario, Usuario
from models.cursos.co_docente_curso import CoDocenteCurso
from models.cursos.curso import AudienciaCurso, Curso, EstadoCurso
from models.cursos.leccion import Leccion
from models.cursos.modulo_curso import ModuloCurso
from models.seguimiento.inscripcion import Inscripcion
from schemas.cursos.esquemas_cursos import CursoCatalogo, CursoCatalogoDetalle, ModuloTemario

AUDIENCIAS_POR_ROL = {
    RolUsuario.ESTUDIANTE: [AudienciaCurso.ESTUDIANTES, AudienciaCurso.TODOS],
    RolUsuario.DOCENTE: [AudienciaCurso.DOCENTES, AudienciaCurso.TODOS],
    # Padres y madres siguen el avance de sus hijos; por ahora no toman cursos.
    RolUsuario.PADRE: [AudienciaCurso.ESTUDIANTES, AudienciaCurso.TODOS],
}


def filtros_visibilidad(usuario: Usuario) -> list:
    """Condiciones para que un curso aparezca en el catálogo de este usuario."""
    filtros = [Curso.estado == EstadoCurso.PUBLICADO]
    audiencias = AUDIENCIAS_POR_ROL.get(usuario.rol)
    if audiencias is not None:
        filtros.append(Curso.audiencia.in_(audiencias))
    return filtros


def tarjeta_catalogo(curso: Curso, conteos: dict) -> dict:
    modulos, lecciones = conteos.get(curso.id, (0, 0))
    return {
        "id": curso.id,
        "titulo": curso.titulo,
        "resumen": curso.resumen,
        "portada_url": curso.portada_url,
        "audiencia": curso.audiencia,
        "modo_ruta": curso.modo_ruta,
        "docente": curso.propietario.nombre_completo,
        "docente_id": curso.propietario_id,
        "docente_foto_url": curso.propietario.foto_url,
        "total_modulos": modulos,
        "total_lecciones": lecciones,
        "publicado_en": curso.publicado_en,
    }


def listar_catalogo(
    sesion_bd: Session, usuario: Usuario, busqueda: str | None, pagina: int, tamano_pagina: int
) -> dict:
    filtros = filtros_visibilidad(usuario)
    if busqueda:
        patron = f"%{busqueda.strip().lower()}%"
        filtros.append(or_(func.lower(Curso.titulo).like(patron), func.lower(Curso.resumen).like(patron)))
    total = sesion_bd.scalar(select(func.count()).select_from(Curso).where(*filtros))
    cursos = sesion_bd.scalars(
        select(Curso)
        .options(selectinload(Curso.propietario))
        .where(*filtros)
        .order_by(Curso.publicado_en.desc())
        .offset((pagina - 1) * tamano_pagina)
        .limit(tamano_pagina)
    ).all()
    conteos = contar_contenido(sesion_bd, [curso.id for curso in cursos], solo_modulos_con_lecciones=True)
    return {
        "elementos": [CursoCatalogo(**tarjeta_catalogo(curso, conteos)) for curso in cursos],
        "total": total,
        "pagina": pagina,
        "tamano_pagina": tamano_pagina,
    }


def consultar_curso_catalogo(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> CursoCatalogoDetalle:
    curso = sesion_bd.scalar(
        select(Curso)
        .options(
            selectinload(Curso.propietario),
            selectinload(Curso.co_docentes).selectinload(CoDocenteCurso.usuario),
            selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.cuestionario),
        )
        .where(Curso.id == curso_id, *filtros_visibilidad(usuario))
    )
    if curso is None:
        raise RecursoNoEncontrado("curso")
    conteos = contar_contenido(sesion_bd, [curso.id], solo_modulos_con_lecciones=True)
    inscrito = sesion_bd.scalar(
        select(Inscripcion.id).where(Inscripcion.curso_id == curso.id, Inscripcion.usuario_id == usuario.id)
    )
    es_docente = curso.propietario_id == usuario.id or any(
        registro.usuario_id == usuario.id for registro in curso.co_docentes
    )
    return CursoCatalogoDetalle(
        **tarjeta_catalogo(curso, conteos),
        descripcion=curso.descripcion,
        co_docentes=[registro.usuario.nombre_completo for registro in curso.co_docentes],
        modulos=[ModuloTemario.model_validate(modulo) for modulo in curso.modulos if modulo.lecciones],
        inscrito=inscrito is not None,
        es_docente_del_curso=es_docente,
    )
