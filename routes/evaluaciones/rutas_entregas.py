"""Exámenes escritos: entregas del estudiante, revisión del docente y descarga de archivos."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from config import obtener_configuracion
from controllers.evaluaciones.servicio_entregas import (
    MAXIMO_ARCHIVOS,
    AdjuntoRecibido,
    enviar_entrega,
    limite_bytes_adjunto,
    listar_entregas,
    obtener_archivo,
    revisar_entrega,
    url_de_archivo,
)
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from dependencies.autenticacion_jwt import obtener_usuario_actual
from exceptions.excepciones_evaluaciones import AdjuntoMuyPesado, EntregaInvalida
from models.autenticacion.usuario import Usuario
from models.evaluaciones.entrega_examen import EstadoEntrega
from schemas.aprendizaje.esquemas_aprendizaje import CursoAula
from schemas.errores.respuestas_openapi import respuestas_error
from schemas.cursos.esquemas_cursos import UrlArchivo
from schemas.evaluaciones.esquemas_evaluaciones import EntregaDocente, SolicitudRevisarEntrega

router_estudiante = APIRouter()
router_docente = APIRouter()
router_archivos = APIRouter()


async def _leer_adjuntos(archivos: list[UploadFile]) -> list[AdjuntoRecibido]:
    """Lee cada archivo sin pasar del límite, para no cargar en memoria archivos enormes."""
    if len(archivos) > MAXIMO_ARCHIVOS:
        raise EntregaInvalida(f"Puedes adjuntar como máximo {MAXIMO_ARCHIVOS} archivos.")
    limite = limite_bytes_adjunto()
    leidos = []
    for archivo in archivos:
        contenido = await archivo.read(limite + 1)
        if len(contenido) > limite:
            raise AdjuntoMuyPesado(obtener_configuracion().megas_maximos_adjunto)
        leidos.append(AdjuntoRecibido(nombre=archivo.filename or "archivo", contenido=contenido))
    return leidos


@router_estudiante.post(
    "/cursos/{curso_id}/lecciones/{leccion_id}/entregas",
    response_model=CursoAula,
    status_code=201,
    summary="Entregar un examen escrito",
    description=(
        f"Texto de la respuesta y hasta {MAXIMO_ARCHIVOS} archivos PDF o Word (`.pdf`, `.doc`, `.docx`) de hasta "
        "`MEGAS_MAXIMOS_ADJUNTO` MB cada uno. Si el docente marcó los archivos como obligatorios, hace falta al "
        "menos uno. Mientras una entrega espera revisión no se puede enviar otra; si se desaprueba, sí."
    ),
    operation_id="entregar_examen",
    responses=respuestas_error(401, 404, 409, 413, 422),
)
async def ruta_entregar(
    curso_id: uuid.UUID,
    leccion_id: uuid.UUID,
    texto: str = Form(default="", description="Respuesta escrita."),
    archivos: list[UploadFile] = File(default_factory=list, description="Archivos PDF o Word."),
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion_bd: Session = Depends(get_db),
):
    aula, _ = enviar_entrega(sesion_bd, usuario, curso_id, leccion_id, texto, await _leer_adjuntos(archivos))
    return aula


@router_docente.get(
    "/{curso_id}/entregas",
    response_model=list[EntregaDocente],
    summary="Listar las entregas de exámenes escritos",
    description="Primero las que esperan revisión (las más antiguas antes); luego las revisadas, de la más reciente.",
    operation_id="listar_entregas_examen",
    responses=respuestas_error(401, 403, 404),
)
def ruta_listar_entregas(
    curso_id: uuid.UUID,
    estado: EstadoEntrega | None = Query(default=None),
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return listar_entregas(sesion_bd, usuario, curso_id, estado)


@router_docente.post(
    "/{curso_id}/entregas/{entrega_id}/revision",
    response_model=EntregaDocente,
    summary="Aprobar o desaprobar una entrega",
    description="Al aprobarla, el examen queda completado para el estudiante. Al desaprobarla hace falta un comentario.",
    operation_id="revisar_entrega_examen",
    responses=respuestas_error(401, 403, 404, 409, 422),
)
def ruta_revisar(
    curso_id: uuid.UUID,
    entrega_id: uuid.UUID,
    datos: SolicitudRevisarEntrega,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    respuesta, _ = revisar_entrega(sesion_bd, usuario, curso_id, entrega_id, datos)
    return respuesta


@router_archivos.get(
    "/archivos/{archivo_id}/url",
    response_model=UrlArchivo,
    summary="URL temporal para descargar un archivo de una entrega",
    description="Solo para el estudiante que lo subió y para los docentes del curso. Funciona igual con R2.",
    operation_id="url_archivo_entrega",
    responses=respuestas_error(401, 404),
)
def ruta_url_archivo(
    archivo_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    return url_de_archivo(sesion_bd, usuario, archivo_id)


@router_archivos.get(
    "/archivos/{archivo_id}",
    response_class=FileResponse,
    summary="Descargar un archivo de una entrega",
    description="Solo para el estudiante que lo subió y para los docentes del curso.",
    operation_id="descargar_archivo_entrega",
    responses=respuestas_error(401, 404),
)
def ruta_descargar(
    archivo_id: uuid.UUID, usuario: Usuario = Depends(obtener_usuario_actual), sesion_bd: Session = Depends(get_db)
):
    ruta, archivo = obtener_archivo(sesion_bd, usuario, archivo_id)
    if isinstance(ruta, str):
        return RedirectResponse(ruta, status_code=307, headers={"Cache-Control": "private, no-store"})
    return FileResponse(
        ruta,
        media_type=archivo.tipo_mime,
        filename=archivo.nombre,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
