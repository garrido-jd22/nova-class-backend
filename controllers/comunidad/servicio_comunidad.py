"""Conversación de las lecciones: quién participa, qué puede hacer y cómo se arma la vista."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from controllers.cursos.servicio_permisos_curso import rol_en_curso
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_aprendizaje import NoInscrito
from exceptions.excepciones_comunidad import MensajeSinPermiso, RespuestaNoDestacable
from models.autenticacion.usuario import Usuario
from models.comunidad.mensaje_leccion import MensajeLeccion, TipoMensaje
from models.cursos.co_docente_curso import CoDocenteCurso
from models.cursos.curso import Curso, EstadoCurso
from models.cursos.leccion import Leccion
from models.cursos.modulo_curso import ModuloCurso
from models.seguimiento.inscripcion import Inscripcion
from schemas.comunidad.esquemas_comunidad import (
    AutorMensaje,
    ConversacionLeccion,
    MensajeRespuesta,
    PreguntaPendiente,
    PreguntasPendientes,
    SolicitudMensaje,
)
from utils.fechas import ahora_utc

MAXIMO_MENSAJES = 200
MAXIMO_PENDIENTES = 50


class _Contexto:
    """Curso, lección y permisos de quien consulta."""

    def __init__(self, curso: Curso, leccion: Leccion, usuario: Usuario, moderador: bool, docentes: set[uuid.UUID]):
        self.curso = curso
        self.leccion = leccion
        self.usuario = usuario
        self.moderador = moderador
        self.docentes = docentes


def _docentes_del_curso(sesion_bd: Session, curso: Curso) -> set[uuid.UUID]:
    co_docentes = sesion_bd.scalars(select(CoDocenteCurso.usuario_id).where(CoDocenteCurso.curso_id == curso.id))
    return {curso.propietario_id, *co_docentes}


def _contexto(sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID) -> _Contexto:
    """Participan los docentes del curso, el administrador y quien esté inscrito en un curso publicado."""
    curso = sesion_bd.get(Curso, curso_id)
    if curso is None:
        raise RecursoNoEncontrado("curso")
    leccion = sesion_bd.scalar(
        select(Leccion).join(ModuloCurso).where(Leccion.id == leccion_id, ModuloCurso.curso_id == curso_id)
    )
    if leccion is None:
        raise RecursoNoEncontrado("lección")

    moderador = rol_en_curso(sesion_bd, curso, usuario) is not None
    if not moderador:
        if curso.estado != EstadoCurso.PUBLICADO:
            raise RecursoNoEncontrado("curso")
        inscrito = sesion_bd.scalar(
            select(Inscripcion.id).where(Inscripcion.curso_id == curso_id, Inscripcion.usuario_id == usuario.id)
        )
        if inscrito is None:
            raise NoInscrito()
    return _Contexto(curso, leccion, usuario, moderador, _docentes_del_curso(sesion_bd, curso))


def _autor(usuario: Usuario, docentes: set[uuid.UUID]) -> AutorMensaje:
    return AutorMensaje(
        id=usuario.id,
        nombre_completo=usuario.nombre_completo,
        rol=usuario.rol,
        foto_url=usuario.foto_url,
        es_docente_del_curso=usuario.id in docentes,
    )


def _vista(mensaje: MensajeLeccion, ctx: _Contexto, raiz: MensajeLeccion | None = None) -> MensajeRespuesta:
    propio = mensaje.autor_id == ctx.usuario.id
    puede_destacar = (
        raiz is not None
        and raiz.tipo == TipoMensaje.PREGUNTA
        and (ctx.moderador or raiz.autor_id == ctx.usuario.id)
    )
    respuestas = [_vista(hija, ctx, mensaje) for hija in mensaje.respuestas] if raiz is None else []
    return MensajeRespuesta(
        id=mensaje.id,
        tipo=mensaje.tipo,
        contenido=mensaje.contenido,
        autor=_autor(mensaje.autor, ctx.docentes),
        creado_en=mensaje.creado_en,
        editado_en=mensaje.editado_en,
        destacada=mensaje.destacada,
        resuelta=mensaje.tipo == TipoMensaje.PREGUNTA and any(r.destacada for r in mensaje.respuestas),
        puede_editar=propio,
        puede_borrar=propio or ctx.moderador,
        puede_destacar=puede_destacar,
        respuestas=respuestas,
    )


def _raiz_de(sesion_bd: Session, mensaje: MensajeLeccion) -> MensajeLeccion:
    if mensaje.padre_id is None:
        return mensaje
    raiz = sesion_bd.get(MensajeLeccion, mensaje.padre_id)
    if raiz is None:  # pragma: no cover - la llave foránea lo impide
        raise RecursoNoEncontrado("mensaje")
    return raiz


def _cargar_raiz(sesion_bd: Session, mensaje_id: uuid.UUID) -> MensajeLeccion:
    sesion_bd.expire_all()
    mensaje = sesion_bd.scalar(
        select(MensajeLeccion)
        .options(selectinload(MensajeLeccion.respuestas))
        .where(MensajeLeccion.id == mensaje_id)
    )
    if mensaje is None:
        raise RecursoNoEncontrado("mensaje")
    return mensaje


# --------------------------
# Conversación
# --------------------------
def listar_mensajes(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID
) -> ConversacionLeccion:
    ctx = _contexto(sesion_bd, usuario, curso_id, leccion_id)
    filtro = (MensajeLeccion.leccion_id == leccion_id, MensajeLeccion.padre_id.is_(None))
    total = sesion_bd.scalar(select(func.count()).select_from(MensajeLeccion).where(*filtro)) or 0
    raices = sesion_bd.scalars(
        select(MensajeLeccion)
        .options(selectinload(MensajeLeccion.respuestas))
        .where(*filtro)
        .order_by(MensajeLeccion.creado_en.desc())
        .limit(MAXIMO_MENSAJES)
    ).all()
    return ConversacionLeccion(
        mensajes=[_vista(raiz, ctx) for raiz in raices], total=total, puede_moderar=ctx.moderador
    )


def publicar_mensaje(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID, leccion_id: uuid.UUID, datos: SolicitudMensaje
) -> MensajeRespuesta:
    ctx = _contexto(sesion_bd, usuario, curso_id, leccion_id)
    mensaje = MensajeLeccion(
        curso_id=curso_id,
        leccion_id=leccion_id,
        autor_id=usuario.id,
        tipo=TipoMensaje(datos.tipo.value),
        contenido=datos.contenido,
    )
    sesion_bd.add(mensaje)
    sesion_bd.commit()
    return _vista(_cargar_raiz(sesion_bd, mensaje.id), ctx)


def _mensaje_con_contexto(sesion_bd: Session, usuario: Usuario, mensaje_id: uuid.UUID) -> tuple[MensajeLeccion, _Contexto]:
    mensaje = sesion_bd.get(MensajeLeccion, mensaje_id)
    if mensaje is None:
        raise RecursoNoEncontrado("mensaje")
    return mensaje, _contexto(sesion_bd, usuario, mensaje.curso_id, mensaje.leccion_id)


def responder_mensaje(
    sesion_bd: Session, usuario: Usuario, mensaje_id: uuid.UUID, contenido: str
) -> MensajeRespuesta:
    """Agrega una respuesta. Responder a una respuesta la cuelga de la misma raíz (un solo nivel)."""
    mensaje, ctx = _mensaje_con_contexto(sesion_bd, usuario, mensaje_id)
    raiz = _raiz_de(sesion_bd, mensaje)
    sesion_bd.add(
        MensajeLeccion(
            curso_id=raiz.curso_id,
            leccion_id=raiz.leccion_id,
            autor_id=usuario.id,
            padre_id=raiz.id,
            tipo=TipoMensaje.RESPUESTA,
            contenido=contenido,
        )
    )
    sesion_bd.commit()
    return _vista(_cargar_raiz(sesion_bd, raiz.id), ctx)


def editar_mensaje(sesion_bd: Session, usuario: Usuario, mensaje_id: uuid.UUID, contenido: str) -> MensajeRespuesta:
    """Solo el autor edita su mensaje. Devuelve la raíz con sus respuestas."""
    mensaje, ctx = _mensaje_con_contexto(sesion_bd, usuario, mensaje_id)
    if mensaje.autor_id != usuario.id:
        raise MensajeSinPermiso("Solo quien escribió el mensaje puede editarlo.")
    if mensaje.contenido != contenido:
        mensaje.contenido = contenido
        mensaje.editado_en = ahora_utc()
        sesion_bd.commit()
    return _vista(_cargar_raiz(sesion_bd, _raiz_de(sesion_bd, mensaje).id), ctx)


def eliminar_mensaje(sesion_bd: Session, usuario: Usuario, mensaje_id: uuid.UUID) -> None:
    """El autor o un docente del curso (o el administrador). Borrar una raíz borra sus respuestas."""
    mensaje, ctx = _mensaje_con_contexto(sesion_bd, usuario, mensaje_id)
    if mensaje.autor_id != usuario.id and not ctx.moderador:
        raise MensajeSinPermiso()
    sesion_bd.delete(mensaje)
    sesion_bd.commit()


def destacar_respuesta(
    sesion_bd: Session, usuario: Usuario, mensaje_id: uuid.UUID, destacada: bool
) -> MensajeRespuesta:
    """Marca la respuesta correcta de una pregunta; solo puede haber una por pregunta."""
    mensaje, ctx = _mensaje_con_contexto(sesion_bd, usuario, mensaje_id)
    raiz = _raiz_de(sesion_bd, mensaje)
    if mensaje.padre_id is None or raiz.tipo != TipoMensaje.PREGUNTA:
        raise RespuestaNoDestacable()
    if not ctx.moderador and raiz.autor_id != usuario.id:
        raise MensajeSinPermiso("Solo un docente del curso o quien preguntó puede destacar una respuesta.")
    if destacada:
        for otra in sesion_bd.scalars(
            select(MensajeLeccion).where(MensajeLeccion.padre_id == raiz.id, MensajeLeccion.destacada.is_(True))
        ):
            otra.destacada = False
    mensaje.destacada = destacada
    sesion_bd.commit()
    return _vista(_cargar_raiz(sesion_bd, raiz.id), ctx)


# --------------------------
# Docente
# --------------------------
def listar_preguntas_pendientes(sesion_bd: Session, usuario: Usuario) -> PreguntasPendientes:
    """Preguntas de los cursos que el usuario enseña, sin respuesta destacada ni respuesta de un docente."""
    co_docencias = select(CoDocenteCurso.curso_id).where(CoDocenteCurso.usuario_id == usuario.id)
    cursos = {
        curso.id: curso
        for curso in sesion_bd.scalars(
            select(Curso).where((Curso.propietario_id == usuario.id) | Curso.id.in_(co_docencias))
        )
    }
    if not cursos:
        return PreguntasPendientes(preguntas=[], total=0)

    docentes = {curso_id: _docentes_del_curso(sesion_bd, curso) for curso_id, curso in cursos.items()}
    preguntas = sesion_bd.scalars(
        select(MensajeLeccion)
        .options(selectinload(MensajeLeccion.respuestas))
        .where(
            MensajeLeccion.curso_id.in_(cursos),
            MensajeLeccion.tipo == TipoMensaje.PREGUNTA,
            MensajeLeccion.padre_id.is_(None),
        )
        .order_by(MensajeLeccion.creado_en)
    ).all()
    pendientes = [
        pregunta
        for pregunta in preguntas
        if not any(r.destacada or r.autor_id in docentes[pregunta.curso_id] for r in pregunta.respuestas)
    ]
    titulos = dict(
        sesion_bd.execute(
            select(Leccion.id, Leccion.titulo).where(Leccion.id.in_({p.leccion_id for p in pendientes}))
        ).all()
    )
    return PreguntasPendientes(
        preguntas=[
            PreguntaPendiente(
                id=p.id,
                curso_id=p.curso_id,
                curso_titulo=cursos[p.curso_id].titulo,
                leccion_id=p.leccion_id,
                leccion_titulo=titulos.get(p.leccion_id, ""),
                autor=_autor(p.autor, docentes[p.curso_id]),
                contenido=p.contenido,
                creado_en=p.creado_en,
                total_respuestas=len(p.respuestas),
            )
            for p in pendientes[:MAXIMO_PENDIENTES]
        ],
        total=len(pendientes),
    )
