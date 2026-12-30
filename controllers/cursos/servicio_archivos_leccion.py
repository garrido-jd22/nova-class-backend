"""Materiales PDF y videos subidos a una lección.

Flujo (igual en local y en R2):
1. El docente pide subir un archivo: se valida tipo y tamaño, se crea la fila sin confirmar y
   se devuelve una URL firmada para hacer PUT directo al almacenamiento. En producción el
   archivo va del navegador a Cloudflare R2 sin pasar por Render.
2. El docente confirma: se revisa que el archivo exista, que su tamaño coincida y que sus
   primeros bytes correspondan al tipo declarado. Si algo falla se borra.
3. Quien puede ver la lección pide una URL firmada `inline` para verlo dentro de NovaClass.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import obtener_configuracion
from controllers.cursos.servicio_cursos import cargar_detalle
from controllers.cursos.servicio_permisos_curso import obtener_curso_editable, rol_en_curso
from controllers.perfiles import servicio_almacenamiento
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_cursos import (
    ArchivoLeccionInvalido,
    ArchivoLeccionMuyPesado,
    ArchivoLeccionPendiente,
)
from models.autenticacion.usuario import Usuario
from models.cursos.archivo_leccion import ArchivoLeccion, TipoArchivoLeccion
from models.cursos.curso import Curso
from models.cursos.leccion import Leccion
from models.cursos.modulo_curso import ModuloCurso
from models.seguimiento.inscripcion import Inscripcion
from schemas.cursos.esquemas_cursos import CursoDetalle, SolicitudSubidaArchivo, SubidaArchivo, UrlArchivo
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.archivos_leccion")

CARPETA = "lecciones"
MAXIMO_POR_LECCION = 15


@dataclass(frozen=True)
class Formato:
    extension: str
    firmas: tuple[tuple[int, bytes], ...]  # (posición, bytes esperados); basta con que una coincida


FORMATOS: dict[TipoArchivoLeccion, dict[str, Formato]] = {
    TipoArchivoLeccion.MATERIAL: {
        "application/pdf": Formato("pdf", ((0, b"%PDF-"),)),
    },
    TipoArchivoLeccion.VIDEO: {
        "video/mp4": Formato("mp4", ((4, b"ftyp"),)),
        "video/webm": Formato("webm", ((0, b"\x1a\x45\xdf\xa3"),)),
    },
}


def limite_megas(tipo: TipoArchivoLeccion) -> int:
    configuracion = obtener_configuracion()
    return configuracion.megas_maximos_video if tipo == TipoArchivoLeccion.VIDEO else configuracion.megas_maximos_material


def _leccion_editable(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID
) -> tuple[Curso, str, Leccion]:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    leccion = sesion_bd.scalar(
        select(Leccion).join(ModuloCurso).where(Leccion.id == leccion_id, ModuloCurso.curso_id == curso.id)
    )
    if leccion is None:
        raise RecursoNoEncontrado("lección")
    return curso, rol, leccion


def _archivo_de(sesion_bd: Session, leccion: Leccion, archivo_id: uuid.UUID) -> ArchivoLeccion:
    archivo = sesion_bd.get(ArchivoLeccion, archivo_id)
    if archivo is None or archivo.leccion_id != leccion.id:
        raise RecursoNoEncontrado("archivo")
    return archivo


# --------------------------
# Docente
# --------------------------
def pedir_subida(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, datos: SolicitudSubidaArchivo
) -> SubidaArchivo:
    curso, _, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    tipo_mime = datos.tipo_mime.split(";")[0].strip().lower()
    formato = FORMATOS[datos.tipo].get(tipo_mime)
    if formato is None:
        permitidos = ", ".join(f.extension.upper() for f in FORMATOS[datos.tipo].values())
        raise ArchivoLeccionInvalido(f"Formato no permitido. Usa {permitidos}.")
    megas = limite_megas(datos.tipo)
    if datos.tamano_bytes > megas * 1024 * 1024:
        raise ArchivoLeccionMuyPesado(megas)
    total = sesion_bd.scalar(
        select(func.count()).select_from(ArchivoLeccion).where(ArchivoLeccion.leccion_id == leccion.id)
    )
    if (total or 0) >= MAXIMO_POR_LECCION:
        raise ArchivoLeccionInvalido(f"Una lección admite como máximo {MAXIMO_POR_LECCION} archivos.")

    clave = servicio_almacenamiento.nueva_clave(f"{CARPETA}/{curso.id}/{leccion.id}", formato.extension)
    archivo = ArchivoLeccion(
        leccion_id=leccion.id,
        tipo=datos.tipo,
        titulo=datos.titulo,
        nombre_original=datos.nombre,
        clave=clave,
        tipo_mime=tipo_mime,
        tamano_bytes=datos.tamano_bytes,
        orden=total or 0,
    )
    sesion_bd.add(archivo)
    sesion_bd.commit()
    url = servicio_almacenamiento.url_subida_firmada(clave, tipo_mime, datos.tamano_bytes)
    minutos = obtener_configuracion().minutos_url_subida
    return SubidaArchivo(
        archivo_id=archivo.id,
        url_subida=url,
        cabeceras={"Content-Type": tipo_mime},
        expira_en=ahora_utc() + timedelta(minutes=minutos),
    )


def confirmar_subida(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, archivo_id: uuid.UUID
) -> CursoDetalle:
    curso, rol, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    archivo = _archivo_de(sesion_bd, leccion, archivo_id)
    if not archivo.confirmado:
        tamano = servicio_almacenamiento.tamano(archivo.clave, privado=True)
        if tamano is None:
            raise ArchivoLeccionPendiente()
        formato = FORMATOS[archivo.tipo].get(archivo.tipo_mime)
        inicio = servicio_almacenamiento.leer_inicio(archivo.clave, privado=True, cantidad=16)
        firma_valida = formato is not None and any(inicio[pos : pos + len(bytes_)] == bytes_ for pos, bytes_ in formato.firmas)
        if tamano != archivo.tamano_bytes or not firma_valida:
            servicio_almacenamiento.eliminar(archivo.clave, privado=True)
            sesion_bd.delete(archivo)
            sesion_bd.commit()
            raise ArchivoLeccionInvalido("El archivo no coincide con el tipo indicado. Revisa que no esté dañado.")
        archivo.confirmado = True
        curso.fecha_actualizacion = ahora_utc()
        sesion_bd.commit()
        logger.info("Archivo de lección subido leccion_id=%s archivo_id=%s bytes=%s", leccion.id, archivo.id, tamano)
    return cargar_detalle(sesion_bd, curso.id, rol)


def eliminar_archivo(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, archivo_id: uuid.UUID
) -> CursoDetalle:
    curso, rol, leccion = _leccion_editable(sesion_bd, usuario, curso_id, leccion_id)
    archivo = _archivo_de(sesion_bd, leccion, archivo_id)
    clave = archivo.clave
    sesion_bd.delete(archivo)
    curso.fecha_actualizacion = ahora_utc()
    sesion_bd.commit()
    servicio_almacenamiento.eliminar(clave, privado=True)
    return cargar_detalle(sesion_bd, curso.id, rol)


# --------------------------
# Ver el archivo (docentes del curso, administradores e inscritos)
# --------------------------
def url_para_ver(sesion_bd: Session, usuario: Usuario, archivo_id: uuid.UUID) -> UrlArchivo:
    fila = sesion_bd.execute(
        select(ArchivoLeccion, Curso)
        .join(Leccion, Leccion.id == ArchivoLeccion.leccion_id)
        .join(ModuloCurso, ModuloCurso.id == Leccion.modulo_id)
        .join(Curso, Curso.id == ModuloCurso.curso_id)
        .where(ArchivoLeccion.id == archivo_id, ArchivoLeccion.confirmado.is_(True))
    ).first()
    if fila is None:
        raise RecursoNoEncontrado("archivo")
    archivo, curso = fila
    puede = rol_en_curso(sesion_bd, curso, usuario) is not None  # docentes del curso y administradores
    if not puede:
        puede = sesion_bd.scalar(
            select(Inscripcion.id).where(Inscripcion.curso_id == curso.id, Inscripcion.usuario_id == usuario.id)
        ) is not None
    if not puede:
        # Igual que con las entregas: a quien no tiene acceso no se le confirma que el archivo existe.
        raise RecursoNoEncontrado("archivo")
    minutos = obtener_configuracion().minutos_url_firmada
    return UrlArchivo(
        url=servicio_almacenamiento.url_lectura_firmada(archivo.clave, archivo.nombre_original, archivo.tipo_mime),
        tipo_mime=archivo.tipo_mime,
        expira_en=ahora_utc() + timedelta(minutes=minutos),
    )
