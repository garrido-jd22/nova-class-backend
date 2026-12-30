"""Exámenes escritos: el estudiante entrega texto y archivos, y el docente aprueba o desaprueba.

Una entrega aprobada completa el examen. Si se desaprueba, el estudiante puede volver a entregar;
mientras una entrega espera revisión no se puede enviar otra. Los archivos van a la carpeta
privada y solo los descargan el estudiante que los subió y los docentes del curso.
"""

import io
import logging
import re
import uuid
import zipfile
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from config import obtener_configuracion
from controllers.aprendizaje.servicio_aprendizaje import (
    armar_aula,
    avisar_si_completo,
    completadas_de,
    lecciones_bloqueadas,
    lecciones_en_orden,
    obtener_inscripcion,
    ultimas_entregas,
)
from controllers.cursos.servicio_permisos_curso import obtener_curso_editable
from controllers.notificaciones import servicio_notificaciones as notificaciones
from controllers.perfiles import servicio_almacenamiento
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_aprendizaje import LeccionBloqueada
from exceptions.excepciones_cursos import CursoSinPermiso
from exceptions.excepciones_evaluaciones import (
    AdjuntoMuyPesado,
    EntregaInvalida,
    EntregaNoPermitida,
    EntregaYaRevisada,
)
from models.autenticacion.usuario import Usuario
from models.cursos.leccion import Leccion, TipoLeccion
from models.cursos.modulo_curso import ModuloCurso
from models.evaluaciones.entrega_examen import ArchivoEntrega, EntregaExamen, EstadoEntrega
from models.seguimiento.inscripcion import Inscripcion
from models.seguimiento.progreso_leccion import ProgresoLeccion
from schemas.aprendizaje.esquemas_aprendizaje import ArchivoEntregaRespuesta, CursoAula
from schemas.cursos.esquemas_cursos import UrlArchivo
from schemas.evaluaciones.esquemas_evaluaciones import EntregaDocente, SolicitudRevisarEntrega
from schemas.usuarios.esquemas_usuarios import UsuarioResumen
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.evaluaciones")

MAXIMO_ARCHIVOS = 5
MAXIMO_TEXTO = 20000
CARPETA = "entregas"


@dataclass(frozen=True)
class FormatoAdjunto:
    extension: str
    tipo_mime: str


PDF = FormatoAdjunto("pdf", "application/pdf")
DOCX = FormatoAdjunto("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
DOC = FormatoAdjunto("doc", "application/msword")
FORMATOS = {"pdf": PDF, "docx": DOCX, "doc": DOC}


@dataclass(frozen=True)
class AdjuntoRecibido:
    nombre: str
    contenido: bytes


def limite_bytes_adjunto() -> int:
    return obtener_configuracion().megas_maximos_adjunto * 1024 * 1024


def _es_docx(contenido: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as archivo:
            return "word/document.xml" in archivo.namelist()
    except zipfile.BadZipFile:
        return False


def _formato(nombre: str, contenido: bytes) -> FormatoAdjunto:
    """Comprueba la extensión y el contenido real del archivo (no basta con el nombre)."""
    formato = FORMATOS.get(Path(nombre).suffix.lower().lstrip("."))
    valido = (
        (formato is PDF and contenido.startswith(b"%PDF-"))
        or (formato is DOCX and contenido.startswith(b"PK\x03\x04") and _es_docx(contenido))
        or (formato is DOC and contenido.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"))
    )
    if not valido:
        raise EntregaInvalida(f"«{_nombre_seguro(nombre)}» no es un PDF ni un documento de Word válido.")
    return formato


def _nombre_seguro(nombre: str) -> str:
    limpio = re.sub(r"[\x00-\x1f\x7f/\\\\]", "", Path(nombre or "archivo").name).strip() or "archivo"
    return limpio[-200:]


# --------------------------
# Estudiante
# --------------------------
def enviar_entrega(
    sesion_bd: Session,
    usuario: Usuario,
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    texto: str,
    adjuntos: list[AdjuntoRecibido],
) -> tuple[CursoAula, EntregaExamen]:
    inscripcion, curso = obtener_inscripcion(sesion_bd, usuario, curso_id)
    lecciones = lecciones_en_orden(curso)
    leccion = next((item for item in lecciones if item.id == leccion_id), None)
    if leccion is None or leccion.tipo != TipoLeccion.EXAMEN_ESCRITO:
        raise RecursoNoEncontrado("examen")
    if leccion.id in lecciones_bloqueadas(curso, lecciones, completadas_de(sesion_bd, inscripcion.id)):
        raise LeccionBloqueada()

    ultima = ultimas_entregas(sesion_bd, inscripcion.id).get(leccion.id)
    if ultima is not None and ultima.estado == EstadoEntrega.PENDIENTE:
        raise EntregaNoPermitida("Tu entrega anterior todavía espera la revisión del docente.")
    if ultima is not None and ultima.estado == EstadoEntrega.APROBADA:
        raise EntregaNoPermitida("Este examen ya está aprobado.")

    texto = texto.strip()
    if len(texto) > MAXIMO_TEXTO:
        raise EntregaInvalida(f"La respuesta puede tener como máximo {MAXIMO_TEXTO} caracteres.")
    if len(adjuntos) > MAXIMO_ARCHIVOS:
        raise EntregaInvalida(f"Puedes adjuntar como máximo {MAXIMO_ARCHIVOS} archivos.")
    if leccion.adjuntos_obligatorios and not adjuntos:
        raise EntregaInvalida("Este examen pide adjuntar al menos un archivo Word o PDF.")
    if not texto and not adjuntos:
        raise EntregaInvalida("Escribe tu respuesta o adjunta un archivo.")

    limite = limite_bytes_adjunto()
    validados = []
    for adjunto in adjuntos:
        if len(adjunto.contenido) > limite:
            raise AdjuntoMuyPesado(obtener_configuracion().megas_maximos_adjunto)
        if not adjunto.contenido:
            raise EntregaInvalida(f"«{_nombre_seguro(adjunto.nombre)}» está vacío.")
        validados.append((adjunto, _formato(adjunto.nombre, adjunto.contenido)))

    guardados: list[str] = []
    try:
        archivos = []
        for orden, (adjunto, formato) in enumerate(validados):
            ruta = servicio_almacenamiento.guardar(
                adjunto.contenido, f"{CARPETA}/{curso.id}", formato.extension, privado=True, tipo_mime=formato.tipo_mime
            )
            guardados.append(ruta)
            archivos.append(
                ArchivoEntrega(
                    nombre=_nombre_seguro(adjunto.nombre),
                    ruta=ruta,
                    tipo_mime=formato.tipo_mime,
                    tamano_bytes=len(adjunto.contenido),
                    orden=orden,
                )
            )
        entrega = EntregaExamen(leccion_id=leccion.id, inscripcion_id=inscripcion.id, texto=texto, archivos=archivos)
        sesion_bd.add(entrega)
        inscripcion.ultima_actividad = ahora_utc()
        sesion_bd.commit()
    except Exception:
        sesion_bd.rollback()
        for ruta in guardados:
            servicio_almacenamiento.eliminar(ruta, privado=True)
        raise
    logger.info("Entrega de examen enviada leccion_id=%s inscripcion_id=%s", leccion.id, inscripcion.id)
    notificaciones.avisar_entrega(sesion_bd, curso, usuario, leccion.titulo)
    return armar_aula(sesion_bd, inscripcion, curso), entrega


def _archivo_permitido(sesion_bd: Session, usuario: Usuario, archivo_id: uuid.UUID) -> ArchivoEntrega:
    """Archivo de una entrega: solo para quien la envió y para los docentes del curso."""
    archivo = sesion_bd.scalar(
        select(ArchivoEntrega)
        .options(selectinload(ArchivoEntrega.entrega).selectinload(EntregaExamen.inscripcion))
        .where(ArchivoEntrega.id == archivo_id)
    )
    if archivo is None:
        raise RecursoNoEncontrado("archivo")
    inscripcion = archivo.entrega.inscripcion
    if inscripcion.usuario_id != usuario.id:
        try:
            obtener_curso_editable(sesion_bd, inscripcion.curso_id, usuario)
        except CursoSinPermiso as error:
            raise RecursoNoEncontrado("archivo") from error
    return archivo


def url_de_archivo(sesion_bd: Session, usuario: Usuario, archivo_id: uuid.UUID) -> UrlArchivo:
    """URL firmada de descarga; funciona igual en local y en R2 y no necesita cookies."""
    archivo = _archivo_permitido(sesion_bd, usuario, archivo_id)
    minutos = obtener_configuracion().minutos_url_firmada
    return UrlArchivo(
        url=servicio_almacenamiento.url_lectura_firmada(archivo.ruta, archivo.nombre, archivo.tipo_mime, adjunto=True),
        tipo_mime=archivo.tipo_mime,
        expira_en=ahora_utc() + timedelta(minutes=minutos),
    )


def obtener_archivo(sesion_bd: Session, usuario: Usuario, archivo_id: uuid.UUID) -> tuple[Path | str, ArchivoEntrega]:
    """Ruta en disco (local) o URL firmada (R2) del archivo de una entrega."""
    archivo = _archivo_permitido(sesion_bd, usuario, archivo_id)
    if servicio_almacenamiento.usa_r2():
        # En R2 el archivo no pasa por el backend: se entrega una URL firmada de descarga.
        url = servicio_almacenamiento.url_lectura_firmada(archivo.ruta, archivo.nombre, archivo.tipo_mime, adjunto=True)
        return url, archivo
    ruta = servicio_almacenamiento.ruta_absoluta(archivo.ruta, privado=True)
    if ruta is None or not ruta.is_file():
        raise RecursoNoEncontrado("archivo")
    return ruta, archivo


# --------------------------
# Docente
# --------------------------
def _a_docente(entrega: EntregaExamen, intento: int) -> EntregaDocente:
    return EntregaDocente(
        id=entrega.id,
        leccion_id=entrega.leccion_id,
        leccion_titulo=entrega.leccion.titulo,
        estudiante=UsuarioResumen.model_validate(entrega.inscripcion.usuario),
        intento=intento,
        texto=entrega.texto,
        estado=entrega.estado,
        comentario=entrega.comentario,
        revisado_por=entrega.revisado_por.nombre_completo if entrega.revisado_por else None,
        fecha_entrega=entrega.fecha_entrega,
        fecha_revision=entrega.fecha_revision,
        archivos=[ArchivoEntregaRespuesta.model_validate(archivo) for archivo in entrega.archivos],
    )


def _entregas_del_curso(sesion_bd: Session, curso_id: uuid.UUID) -> list[EntregaExamen]:
    return list(
        sesion_bd.scalars(
            select(EntregaExamen)
            .join(Leccion, Leccion.id == EntregaExamen.leccion_id)
            .join(ModuloCurso, ModuloCurso.id == Leccion.modulo_id)
            .options(
                selectinload(EntregaExamen.archivos),
                selectinload(EntregaExamen.leccion),
                selectinload(EntregaExamen.revisado_por),
                selectinload(EntregaExamen.inscripcion).selectinload(Inscripcion.usuario),
            )
            .where(ModuloCurso.curso_id == curso_id)
            .order_by(EntregaExamen.fecha_entrega)
        ).all()
    )


def _con_intentos(entregas: list[EntregaExamen]) -> list[tuple[EntregaExamen, int]]:
    contador: dict[tuple[uuid.UUID, uuid.UUID], int] = {}
    resultado = []
    for entrega in entregas:
        clave = (entrega.leccion_id, entrega.inscripcion_id)
        contador[clave] = contador.get(clave, 0) + 1
        resultado.append((entrega, contador[clave]))
    return resultado


def listar_entregas(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, estado: EstadoEntrega | None
) -> list[EntregaDocente]:
    """Entregas del curso: primero las que esperan revisión (las más antiguas antes)."""
    curso, _ = obtener_curso_editable(sesion_bd, curso_id, usuario)
    filas = _con_intentos(_entregas_del_curso(sesion_bd, curso.id))
    if estado is not None:
        filas = [fila for fila in filas if fila[0].estado == estado]
    pendientes = [fila for fila in filas if fila[0].estado == EstadoEntrega.PENDIENTE]
    revisadas = [fila for fila in filas if fila[0].estado != EstadoEntrega.PENDIENTE]
    revisadas.sort(key=lambda fila: fila[0].fecha_revision or fila[0].fecha_entrega, reverse=True)
    return [_a_docente(entrega, intento) for entrega, intento in pendientes + revisadas]


def contar_pendientes(sesion_bd: Session, curso_id: uuid.UUID) -> int:
    return sum(1 for entrega in _entregas_del_curso(sesion_bd, curso_id) if entrega.estado == EstadoEntrega.PENDIENTE)


def revisar_entrega(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, entrega_id: uuid.UUID, datos: SolicitudRevisarEntrega
) -> tuple[EntregaDocente, EntregaExamen]:
    curso, _ = obtener_curso_editable(sesion_bd, curso_id, usuario)
    filas = dict((entrega.id, (entrega, intento)) for entrega, intento in _con_intentos(_entregas_del_curso(sesion_bd, curso.id)))
    if entrega_id not in filas:
        raise RecursoNoEncontrado("entrega")
    entrega, intento = filas[entrega_id]
    if entrega.estado != EstadoEntrega.PENDIENTE:
        raise EntregaYaRevisada()

    entrega.estado = EstadoEntrega.APROBADA if datos.aprobada else EstadoEntrega.RECHAZADA
    entrega.comentario = datos.comentario
    entrega.revisado_por_id = usuario.id
    entrega.fecha_revision = ahora_utc()
    if datos.aprobada and sesion_bd.get(ProgresoLeccion, (entrega.inscripcion_id, entrega.leccion_id)) is None:
        sesion_bd.add(ProgresoLeccion(inscripcion_id=entrega.inscripcion_id, leccion_id=entrega.leccion_id))
    sesion_bd.commit()
    sesion_bd.refresh(entrega)
    logger.info("Entrega revisada entrega_id=%s aprobada=%s revisor_id=%s", entrega.id, datos.aprobada, usuario.id)
    notificaciones.avisar_revision(sesion_bd, curso, entrega.inscripcion.usuario_id, entrega.leccion.titulo, datos.aprobada)
    if datos.aprobada:
        avisar_si_completo(sesion_bd, entrega.inscripcion)
    return _a_docente(entrega, intento), entrega
