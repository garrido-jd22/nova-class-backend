"""Constructor de cursos: datos generales, publicación y co-docentes. Docentes y administradores."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Response, UploadFile, status
from sqlalchemy.orm import Session

from controllers.correo.servicio_correo import enviar_correo
from controllers.cursos.servicio_cursos import (
    actualizar_curso,
    agregar_co_docente,
    cambiar_portada,
    cambiar_publicacion,
    consultar_curso,
    crear_curso,
    eliminar_curso,
    listar_mis_cursos,
    quitar_co_docente,
    quitar_portada,
)
from controllers.perfiles.servicio_imagenes import leer_imagen_limitada
from database.database import get_db
from dependencies.acceso_por_rol import requerir_docente
from models.autenticacion.usuario import Usuario
from schemas.cursos.esquemas_cursos import (
    CursoDetalle,
    CursoResumen,
    SolicitudActualizarCurso,
    SolicitudAgregarCoDocente,
    SolicitudCrearCurso,
)
from schemas.errores.respuestas_openapi import respuestas_error

router = APIRouter()


@router.get(
    "",
    response_model=list[CursoResumen],
    summary="Listar mis cursos",
    description="Docente: cursos propios y donde es co-docente. Administrador: todos los cursos.",
    operation_id="listar_mis_cursos",
    responses=respuestas_error(401, 403),
)
def ruta_listar(usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)):
    return listar_mis_cursos(sesion_bd, usuario)


@router.post(
    "",
    response_model=CursoDetalle,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un curso",
    description="El curso nace como **borrador** y quien lo crea queda como propietario.",
    operation_id="crear_curso",
    responses=respuestas_error(401, 403, 422),
)
def ruta_crear(
    datos: SolicitudCrearCurso, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)
):
    return crear_curso(sesion_bd, usuario, datos)


@router.get(
    "/{curso_id}",
    response_model=CursoDetalle,
    summary="Consultar un curso para editarlo",
    description="Incluye módulos, lecciones, recursos y co-docentes.",
    operation_id="consultar_curso",
    responses=respuestas_error(401, 403, 404),
)
def ruta_consultar(
    curso_id: uuid.UUID, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)
):
    return consultar_curso(sesion_bd, usuario, curso_id)


@router.patch(
    "/{curso_id}",
    response_model=CursoDetalle,
    summary="Actualizar los datos generales",
    description="Título, resumen, descripción y audiencia. Solo se aplican los campos enviados.",
    operation_id="actualizar_curso",
    responses=respuestas_error(401, 403, 404, 422),
)
def ruta_actualizar(
    curso_id: uuid.UUID,
    datos: SolicitudActualizarCurso,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return actualizar_curso(sesion_bd, usuario, curso_id, datos)


@router.put(
    "/{curso_id}/portada",
    response_model=CursoDetalle,
    summary="Subir la portada del curso",
    description=(
        "JPG, PNG o WebP de hasta `MEGAS_MAXIMOS_IMAGEN` MB. Se recorta al centro a 1280×720 "
        "y se guarda como WebP sin metadatos. Sin portada, el curso muestra sus iniciales."
    ),
    operation_id="subir_portada_curso",
    responses=respuestas_error(401, 403, 404, 413, 422),
)
async def ruta_subir_portada(
    curso_id: uuid.UUID,
    archivo: UploadFile = File(description="Imagen JPG, PNG o WebP."),
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return cambiar_portada(sesion_bd, usuario, curso_id, await leer_imagen_limitada(archivo))


@router.delete(
    "/{curso_id}/portada",
    response_model=CursoDetalle,
    summary="Quitar la portada del curso",
    operation_id="quitar_portada_curso",
    responses=respuestas_error(401, 403, 404),
)
def ruta_quitar_portada(
    curso_id: uuid.UUID, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)
):
    return quitar_portada(sesion_bd, usuario, curso_id)


@router.delete(
    "/{curso_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un curso",
    description="Solo el propietario o un administrador. Borra también todo su contenido.",
    operation_id="eliminar_curso",
    responses=respuestas_error(401, 403, 404),
)
def ruta_eliminar(
    curso_id: uuid.UUID, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)
):
    eliminar_curso(sesion_bd, usuario, curso_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{curso_id}/publicar",
    response_model=CursoDetalle,
    summary="Publicar el curso",
    description="Lo muestra en el catálogo de su audiencia. Requiere al menos una lección.",
    operation_id="publicar_curso",
    responses=respuestas_error(401, 403, 404, 409),
)
def ruta_publicar(
    curso_id: uuid.UUID, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)
):
    return cambiar_publicacion(sesion_bd, usuario, curso_id, publicar=True)


@router.post(
    "/{curso_id}/despublicar",
    response_model=CursoDetalle,
    summary="Volver a borrador",
    description="Oculta el curso del catálogo.",
    operation_id="despublicar_curso",
    responses=respuestas_error(401, 403, 404),
)
def ruta_despublicar(
    curso_id: uuid.UUID, usuario: Usuario = Depends(requerir_docente), sesion_bd: Session = Depends(get_db)
):
    return cambiar_publicacion(sesion_bd, usuario, curso_id, publicar=False)


@router.post(
    "/{curso_id}/co-docentes",
    response_model=CursoDetalle,
    status_code=status.HTTP_201_CREATED,
    summary="Agregar un co-docente",
    description="Por correo. La persona debe tener rol docente. Recibe un aviso por correo.",
    operation_id="agregar_co_docente",
    responses=respuestas_error(401, 403, 404, 409, 422),
)
def ruta_agregar_co_docente(
    curso_id: uuid.UUID,
    datos: SolicitudAgregarCoDocente,
    tareas: BackgroundTasks,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    detalle, aviso = agregar_co_docente(sesion_bd, usuario, curso_id, datos.correo)
    tareas.add_task(enviar_correo, aviso)
    return detalle


@router.delete(
    "/{curso_id}/co-docentes/{usuario_id}",
    response_model=CursoDetalle,
    summary="Quitar un co-docente",
    operation_id="quitar_co_docente",
    responses=respuestas_error(401, 403, 404),
)
def ruta_quitar_co_docente(
    curso_id: uuid.UUID,
    usuario_id: uuid.UUID,
    usuario: Usuario = Depends(requerir_docente),
    sesion_bd: Session = Depends(get_db),
):
    return quitar_co_docente(sesion_bd, usuario, curso_id, usuario_id)
