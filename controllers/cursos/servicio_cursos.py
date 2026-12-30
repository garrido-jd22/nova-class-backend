"""Cursos: creación, edición, publicación y co-docentes."""

import logging
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from controllers.notificaciones import servicio_notificaciones as notificaciones
from controllers.correo.mensajes_correo import correo_co_docente_agregado
from controllers.correo.servicio_correo import MensajeCorreo
from controllers.cursos import limpieza_archivos_leccion as archivos_leccion
from controllers.evaluaciones import archivos_entregas
from controllers.perfiles import servicio_almacenamiento
from controllers.perfiles.servicio_imagenes import PORTADA_CURSO, procesar_imagen
from controllers.cursos.servicio_permisos_curso import exigir_propietario_o_admin, obtener_curso_editable
from exceptions.excepciones_cursos import CoDocenteInvalido, CursoIncompleto
from models.autenticacion.usuario import RolUsuario, Usuario
from models.cursos.co_docente_curso import CoDocenteCurso
from models.cursos.curso import Curso, EstadoCurso
from models.cursos.leccion import Leccion, TipoLeccion
from models.evaluaciones.cuestionario import Cuestionario
from models.cursos.modulo_curso import ModuloCurso
from schemas.cursos.esquemas_cursos import (
    CursoDetalle,
    CursoResumen,
    RolEnCurso,
    SolicitudActualizarCurso,
    SolicitudCrearCurso,
)
from schemas.usuarios.esquemas_usuarios import UsuarioResumen
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.cursos")


def contar_contenido(
    sesion_bd: Session, cursos_ids: list[uuid.UUID], solo_modulos_con_lecciones: bool = False
) -> dict[uuid.UUID, tuple[int, int]]:
    """Módulos y lecciones por curso, en una sola consulta.

    El catálogo cuenta solo los módulos con lecciones, que son los que ve el estudiante.
    """
    if not cursos_ids:
        return {}
    consulta = select(
        ModuloCurso.curso_id,
        func.count(func.distinct(ModuloCurso.id)),
        func.count(Leccion.id),
    )
    if solo_modulos_con_lecciones:
        consulta = consulta.join(Leccion, Leccion.modulo_id == ModuloCurso.id)
    else:
        consulta = consulta.outerjoin(Leccion, Leccion.modulo_id == ModuloCurso.id)
    filas = sesion_bd.execute(
        consulta.where(ModuloCurso.curso_id.in_(cursos_ids)).group_by(ModuloCurso.curso_id)
    ).all()
    return {curso_id: (modulos, lecciones) for curso_id, modulos, lecciones in filas}


def cargar_detalle(sesion_bd: Session, curso_id: uuid.UUID, rol: RolEnCurso) -> CursoDetalle:
    curso = sesion_bd.scalar(
        select(Curso)
        .options(
            selectinload(Curso.propietario),
            selectinload(Curso.co_docentes).selectinload(CoDocenteCurso.usuario),
            selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.recursos),
            selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.archivos),
            selectinload(Curso.modulos).selectinload(ModuloCurso.lecciones).selectinload(Leccion.cuestionario),
        )
        .where(Curso.id == curso_id)
        .execution_options(populate_existing=True)
    )
    return CursoDetalle.model_validate(curso).model_copy(update={"mi_rol": rol})


def listar_mis_cursos(sesion_bd: Session, usuario: Usuario) -> list[CursoResumen]:
    """Docente: cursos propios y donde es co-docente. Administrador: todos los cursos."""
    consulta = select(Curso).options(selectinload(Curso.propietario)).order_by(Curso.fecha_actualizacion.desc())
    co_docencias = set(
        sesion_bd.scalars(select(CoDocenteCurso.curso_id).where(CoDocenteCurso.usuario_id == usuario.id)).all()
    )
    if usuario.rol != RolUsuario.ADMINISTRADOR:
        consulta = consulta.where(or_(Curso.propietario_id == usuario.id, Curso.id.in_(co_docencias)))
    cursos = sesion_bd.scalars(consulta).all()
    conteos = contar_contenido(sesion_bd, [curso.id for curso in cursos])

    def rol(curso: Curso) -> RolEnCurso:
        if curso.propietario_id == usuario.id:
            return RolEnCurso.PROPIETARIO
        if curso.id in co_docencias:
            return RolEnCurso.CO_DOCENTE
        return RolEnCurso.ADMINISTRADOR

    return [
        CursoResumen(
            id=curso.id,
            titulo=curso.titulo,
            resumen=curso.resumen,
            portada_url=curso.portada_url,
            audiencia=curso.audiencia,
            estado=curso.estado,
            propietario=UsuarioResumen.model_validate(curso.propietario),
            mi_rol=rol(curso),
            total_modulos=conteos.get(curso.id, (0, 0))[0],
            total_lecciones=conteos.get(curso.id, (0, 0))[1],
            fecha_actualizacion=curso.fecha_actualizacion,
        )
        for curso in cursos
    ]


def crear_curso(sesion_bd: Session, usuario: Usuario, datos: SolicitudCrearCurso) -> CursoDetalle:
    curso = Curso(
        propietario_id=usuario.id,
        titulo=datos.titulo,
        resumen=datos.resumen.strip(),
        descripcion=datos.descripcion.strip(),
        audiencia=datos.audiencia,
        modo_ruta=datos.modo_ruta,
    )
    sesion_bd.add(curso)
    sesion_bd.commit()
    logger.info("Curso creado curso_id=%s propietario_id=%s", curso.id, usuario.id)
    return cargar_detalle(sesion_bd, curso.id, RolEnCurso.PROPIETARIO)


def consultar_curso(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    return cargar_detalle(sesion_bd, curso.id, rol)


def actualizar_curso(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, datos: SolicitudActualizarCurso
) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    for campo, valor in datos.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(curso, campo, valor.strip() if isinstance(valor, str) else valor)
    sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)


def cambiar_portada(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, contenido: bytes) -> CursoDetalle:
    """Guarda la portada del curso (16:9, WebP) y borra la anterior."""
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    webp = procesar_imagen(contenido, PORTADA_CURSO)
    ruta = servicio_almacenamiento.guardar(webp, PORTADA_CURSO.carpeta, "webp", tipo_mime="image/webp")
    anterior = curso.portada_ruta
    curso.portada_ruta = ruta
    sesion_bd.commit()
    servicio_almacenamiento.eliminar(anterior)
    logger.info("Portada de curso actualizada curso_id=%s usuario_id=%s", curso.id, usuario.id)
    return cargar_detalle(sesion_bd, curso.id, rol)


def quitar_portada(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    anterior = curso.portada_ruta
    curso.portada_ruta = None
    sesion_bd.commit()
    servicio_almacenamiento.eliminar(anterior)
    return cargar_detalle(sesion_bd, curso.id, rol)


def eliminar_curso(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID) -> None:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    exigir_propietario_o_admin(rol)
    portada = curso.portada_ruta
    adjuntos = archivos_entregas.rutas_de_archivos(sesion_bd, ModuloCurso.curso_id == curso.id)
    materiales = archivos_leccion.claves_de_archivos(sesion_bd, ModuloCurso.curso_id == curso.id)
    sesion_bd.delete(curso)
    sesion_bd.commit()
    servicio_almacenamiento.eliminar(portada)
    archivos_entregas.borrar(adjuntos)
    archivos_leccion.borrar_archivos(materiales)
    logger.info("Curso eliminado curso_id=%s usuario_id=%s", curso_id, usuario.id)


def cambiar_publicacion(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, publicar: bool) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    primera_publicacion = publicar and curso.publicado_en is None
    if publicar:
        elementos = sesion_bd.scalars(
            select(Leccion)
            .join(ModuloCurso)
            .options(selectinload(Leccion.cuestionario).selectinload(Cuestionario.preguntas))
            .where(ModuloCurso.curso_id == curso.id)
        ).all()
        if not elementos:
            raise CursoIncompleto()
        sin_preguntas = next(
            (
                item
                for item in elementos
                if item.tipo == TipoLeccion.CUESTIONARIO and (item.cuestionario is None or not item.cuestionario.preguntas)
            ),
            None,
        )
        if sin_preguntas is not None:
            raise CursoIncompleto(f"El cuestionario «{sin_preguntas.titulo}» todavía no tiene preguntas.")
        curso.estado = EstadoCurso.PUBLICADO
        curso.publicado_en = curso.publicado_en or ahora_utc()
    else:
        curso.estado = EstadoCurso.BORRADOR
    sesion_bd.commit()
    logger.info("Curso %s curso_id=%s", "publicado" if publicar else "despublicado", curso.id)
    if primera_publicacion:
        notificaciones.avisar_curso_nuevo(sesion_bd, curso)
    return cargar_detalle(sesion_bd, curso.id, rol)


def agregar_co_docente(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, correo: str
) -> tuple[CursoDetalle, MensajeCorreo]:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    exigir_propietario_o_admin(rol)

    invitado = sesion_bd.scalar(select(Usuario).where(Usuario.correo == correo))
    if invitado is None or not invitado.activo:
        raise CoDocenteInvalido("No hay una cuenta activa con ese correo.")
    if invitado.rol not in {RolUsuario.DOCENTE, RolUsuario.ADMINISTRADOR}:
        raise CoDocenteInvalido("Esa persona todavía no es docente. Debe solicitar el rol al administrador.")
    if invitado.id == curso.propietario_id:
        raise CoDocenteInvalido("Esa persona ya es la propietaria del curso.")
    if sesion_bd.get(CoDocenteCurso, (curso.id, invitado.id)) is not None:
        raise CoDocenteInvalido("Esa persona ya es co-docente del curso.")

    sesion_bd.add(CoDocenteCurso(curso_id=curso.id, usuario_id=invitado.id))
    sesion_bd.commit()
    logger.info("Co-docente agregado curso_id=%s usuario_id=%s", curso.id, invitado.id)
    aviso = correo_co_docente_agregado(
        invitado.correo, invitado.nombres, curso.titulo, usuario.nombre_completo, str(curso.id)
    )
    return cargar_detalle(sesion_bd, curso.id, rol), aviso


def quitar_co_docente(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, usuario_id: uuid.UUID
) -> CursoDetalle:
    curso, rol = obtener_curso_editable(sesion_bd, curso_id, usuario)
    exigir_propietario_o_admin(rol)
    registro = sesion_bd.get(CoDocenteCurso, (curso.id, usuario_id))
    if registro is not None:
        sesion_bd.delete(registro)
        sesion_bd.commit()
    return cargar_detalle(sesion_bd, curso.id, rol)
