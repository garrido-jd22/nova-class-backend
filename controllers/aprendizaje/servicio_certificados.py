"""Emisión y verificación de certificados.

El curso se aprueba al completar todas sus lecciones; las que tienen cuestionario solo se
completan aprobándolo, así que no hace falta otra regla.
"""

import logging
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from controllers.aprendizaje.servicio_aprendizaje import completadas_de, lecciones_en_orden, obtener_inscripcion
from controllers.correo.mensajes_correo import correo_certificado_emitido
from controllers.correo.servicio_correo import MensajeCorreo
from exceptions.excepcion_aplicacion import RecursoNoEncontrado
from exceptions.excepciones_aprendizaje import CursoSinTerminar
from models.autenticacion.usuario import Usuario
from models.seguimiento.certificado import Certificado
from schemas.certificados.esquemas_certificados import CertificadoRespuesta

logger = logging.getLogger("novaclass.certificados")

# Sin 0/O ni 1/I/L para que el código se pueda dictar sin confusiones.
ALFABETO_CODIGO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def _nuevo_codigo(sesion_bd: Session) -> str:
    while True:
        cuerpo = "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(8))
        codigo = f"NC-{cuerpo[:4]}-{cuerpo[4:]}"
        if sesion_bd.scalar(select(Certificado.id).where(Certificado.codigo == codigo)) is None:
            return codigo


def certificado_de(sesion_bd: Session, usuario_id: uuid.UUID, curso_id: uuid.UUID) -> Certificado | None:
    return sesion_bd.scalar(
        select(Certificado).where(Certificado.usuario_id == usuario_id, Certificado.curso_id == curso_id)
    )


def obtener_certificado(
    sesion_bd: Session, usuario: Usuario, curso_id: uuid.UUID
) -> tuple[CertificadoRespuesta, bool, MensajeCorreo | None]:
    """Emite el certificado si el curso está completo. Repetirlo devuelve el mismo.

    Devuelve el certificado, si es nuevo y el correo de felicitación por enviar.
    """
    existente = certificado_de(sesion_bd, usuario.id, curso_id)
    if existente is not None:
        return CertificadoRespuesta.model_validate(existente), False, None

    inscripcion, curso = obtener_inscripcion(sesion_bd, usuario, curso_id)
    lecciones = lecciones_en_orden(curso)
    completadas = completadas_de(sesion_bd, inscripcion.id)
    if not lecciones or any(leccion.id not in completadas for leccion in lecciones):
        raise CursoSinTerminar()

    duraciones = [leccion.duracion_minutos for leccion in lecciones if leccion.duracion_minutos]
    certificado = Certificado(
        codigo=_nuevo_codigo(sesion_bd),
        usuario_id=usuario.id,
        curso_id=curso.id,
        nombre_estudiante=usuario.nombre_completo,
        titulo_curso=curso.titulo,
        docentes=", ".join(
            [curso.propietario.nombre_completo, *(registro.usuario.nombre_completo for registro in curso.co_docentes)]
        ),
        minutos_totales=sum(duraciones) or None,
    )
    sesion_bd.add(certificado)
    sesion_bd.commit()
    logger.info("Certificado emitido codigo=%s curso_id=%s usuario_id=%s", certificado.codigo, curso.id, usuario.id)
    aviso = correo_certificado_emitido(usuario.correo, usuario.nombres, curso.titulo, certificado.codigo)
    return CertificadoRespuesta.model_validate(certificado), True, aviso


def listar_mis_certificados(sesion_bd: Session, usuario: Usuario) -> list[CertificadoRespuesta]:
    certificados = sesion_bd.scalars(
        select(Certificado).where(Certificado.usuario_id == usuario.id).order_by(Certificado.fecha_emision.desc())
    ).all()
    return [CertificadoRespuesta.model_validate(certificado) for certificado in certificados]


def verificar_certificado(sesion_bd: Session, codigo: str) -> CertificadoRespuesta:
    certificado = sesion_bd.scalar(select(Certificado).where(Certificado.codigo == codigo.strip().upper()))
    if certificado is None:
        raise RecursoNoEncontrado("certificado")
    return CertificadoRespuesta.model_validate(certificado)
