"""Módulos y lecciones de un curso: crear, editar, borrar y ordenar."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from controllers.notificaciones import servicio_notificaciones as notificaciones
from controllers.cursos import limpieza_archivos_leccion as archivos_leccion
from controllers.cursos.servicio_cursos import cargar_detalle
from controllers.cursos.servicio_permisos_curso import obtener_curso_editable
from controllers.evaluaciones import archivos_entregas
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_cursos import OrdenInvalido
from models.autenticacion.usuario import Usuario
from models.cursos.curso import Curso, EstadoCurso
from models.cursos.leccion import Leccion, TipoLeccion
from models.cursos.modulo_curso import ModuloCurso
from models.cursos.recurso_leccion import RecursoLeccion
from schemas.cursos.esquemas_cursos import (
    CursoDetalle,
    RecursoEntrada,
    SolicitudActualizarLeccion,
    SolicitudActualizarModulo,
    SolicitudLeccion,
    SolicitudModulo,
)
from utils.fechas import ahora_utc


def _tocar(curso: Curso) -> None:
    """Marca el curso como actualizado cuando cambia su contenido."""
    curso.fecha_actualizacion = ahora_utc()


def _modulo_del_curso(sesion_bd: Session, curso: Curso, modulo_id: uuid.UUID) -> ModuloCurso:
    modulo = sesion_bd.get(ModuloCurso, modulo_id)
    if modulo is None or modulo.curso_id != curso.id:
        raise RecursoNoEncontrado("módulo")
    return modulo


def _leccion_del_curso(sesion_bd: Session, curso: Curso, leccion_id: uuid.UUID) -> Leccion:
    leccion = sesion_bd.scalar(
        select(Leccion).join(ModuloCurso).where(Leccion.id == leccion_id, ModuloCurso.curso_id == curso.id)
    )
    if leccion is None:
        raise RecursoNoEncontrado("lección")
    return leccion


def _recursos(entradas: list[RecursoEntrada]) -> list[RecursoLeccion]:
    return [RecursoLeccion(titulo=r.titulo, url=r.url, orden=indice) for indice, r in enumerate(entradas)]


# --------------------------
# Módulos
# --------------------------
def crear_modulo(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, datos: SolicitudModulo) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    siguiente = sesion_bd.scalar(
        select(func.coalesce(func.max(ModuloCurso.orden), -1) + 1).where(ModuloCurso.curso_id == curso.id)
    )
    sesion_bd.add(
        ModuloCurso(curso_id=curso.id, titulo=datos.titulo, descripcion=datos.descripcion.strip(), orden=siguiente)
    )
    _tocar(curso)
    sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)


def actualizar_modulo(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, modulo_id: uuid.UUID, datos: SolicitudActualizarModulo
) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    modulo = _modulo_del_curso(sesion_bd, curso, modulo_id)
    for campo, valor in datos.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(modulo, campo, valor.strip() if isinstance(valor, str) else valor)
    _tocar(curso)
    sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)


def eliminar_modulo(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, modulo_id: uuid.UUID) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    modulo = _modulo_del_curso(sesion_bd, curso, modulo_id)
    adjuntos = archivos_entregas.rutas_de_archivos(sesion_bd, ModuloCurso.id == modulo.id)
    materiales = archivos_leccion.claves_de_archivos(sesion_bd, ModuloCurso.id == modulo.id)
    sesion_bd.delete(modulo)
    _tocar(curso)
    sesion_bd.commit()
    archivos_entregas.borrar(adjuntos)
    archivos_leccion.borrar_archivos(materiales)
    return cargar_detalle(sesion_bd, curso.id, rol)


def ordenar_modulos(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, ids: list[uuid.UUID]) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    modulos = {m.id: m for m in sesion_bd.scalars(select(ModuloCurso).where(ModuloCurso.curso_id == curso.id))}
    if len(ids) != len(modulos) or set(ids) != set(modulos):
        raise OrdenInvalido()
    for indice, modulo_id in enumerate(ids):
        modulos[modulo_id].orden = indice
    _tocar(curso)
    sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)


# --------------------------
# Lecciones
# --------------------------
def crear_leccion(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, modulo_id: uuid.UUID, datos: SolicitudLeccion
) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    modulo = _modulo_del_curso(sesion_bd, curso, modulo_id)
    siguiente = sesion_bd.scalar(
        select(func.coalesce(func.max(Leccion.orden), -1) + 1).where(Leccion.modulo_id == modulo.id)
    )
    es_leccion = datos.tipo == TipoLeccion.LECCION
    sesion_bd.add(
        Leccion(
            modulo_id=modulo.id,
            tipo=datos.tipo,
            titulo=datos.titulo,
            contenido=datos.contenido,
            # El video y los materiales son solo de las lecciones; el cuestionario se arma aparte.
            url_video=datos.url_video if es_leccion else None,
            duracion_minutos=datos.duracion_minutos,
            orden=siguiente,
            recursos=_recursos(datos.recursos) if es_leccion else [],
            adjuntos_obligatorios=datos.tipo == TipoLeccion.EXAMEN_ESCRITO and datos.adjuntos_obligatorios,
        )
    )
    _tocar(curso)
    sesion_bd.commit()
    if curso.estado == EstadoCurso.PUBLICADO:
        notificaciones.avisar_contenido_nuevo(sesion_bd, curso, datos.titulo)
    return cargar_detalle(sesion_bd, curso.id, rol)


def actualizar_leccion(
    sesion_bd: Session,
    usuario: Usuario,
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    datos: SolicitudActualizarLeccion,
) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    leccion = _leccion_del_curso(sesion_bd, curso, leccion_id)
    es_leccion = leccion.tipo == TipoLeccion.LECCION
    solo_lecciones = {"url_video", "recursos"}
    # `url_video` y `duracion_minutos` se pueden borrar enviando null; el resto solo se cambia si llega un valor.
    for campo, valor in datos.model_dump(exclude_unset=True, exclude={"recursos", "adjuntos_obligatorios"}).items():
        if campo in solo_lecciones and not es_leccion:
            continue
        if valor is not None or campo in {"url_video", "duracion_minutos"}:
            setattr(leccion, campo, valor)
    if datos.recursos is not None and es_leccion:
        leccion.recursos = _recursos(datos.recursos)
    if datos.adjuntos_obligatorios is not None and leccion.tipo == TipoLeccion.EXAMEN_ESCRITO:
        leccion.adjuntos_obligatorios = datos.adjuntos_obligatorios
    _tocar(curso)
    sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)


def eliminar_leccion(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    leccion = _leccion_del_curso(sesion_bd, curso, leccion_id)
    adjuntos = archivos_entregas.rutas_de_archivos(sesion_bd, Leccion.id == leccion.id)
    materiales = archivos_leccion.claves_de_archivos(sesion_bd, Leccion.id == leccion.id)
    sesion_bd.delete(leccion)
    _tocar(curso)
    sesion_bd.commit()
    archivos_entregas.borrar(adjuntos)
    archivos_leccion.borrar_archivos(materiales)
    return cargar_detalle(sesion_bd, curso.id, rol)


def ordenar_lecciones(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, modulo_id: uuid.UUID, ids: list[uuid.UUID]
) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    modulo = _modulo_del_curso(sesion_bd, curso, modulo_id)
    lecciones = {l.id: l for l in sesion_bd.scalars(select(Leccion).where(Leccion.modulo_id == modulo.id))}
    if len(ids) != len(lecciones) or set(ids) != set(lecciones):
        raise OrdenInvalido()
    for indice, leccion_id in enumerate(ids):
        lecciones[leccion_id].orden = indice
    _tocar(curso)
    sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)
