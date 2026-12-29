"""Lectura y edición de la apariencia de la plataforma."""

import logging

from sqlalchemy.orm import Session

from models.autenticacion.usuario import Usuario
from models.plataforma.configuracion_plataforma import (
    ID_CONFIGURACION,
    ColorMarca,
    ConfiguracionPlataforma,
)
from schemas.plataforma.esquemas_plataforma import ConfiguracionRespuesta, SolicitudConfiguracion
from utils.fechas import ahora_utc

logger = logging.getLogger("novaclass.plataforma")


def consultar_configuracion(sesion_bd: Session) -> ConfiguracionRespuesta:
    """Devuelve el color guardado o, si nunca se editó, el azul de fábrica."""
    configuracion = sesion_bd.get(ConfiguracionPlataforma, ID_CONFIGURACION)
    if configuracion is None:
        return ConfiguracionRespuesta(color=ColorMarca.AZUL)
    return ConfiguracionRespuesta.model_validate(configuracion)


def actualizar_configuracion(
    sesion_bd: Session, administrador: Usuario, datos: SolicitudConfiguracion
) -> ConfiguracionRespuesta:
    configuracion = sesion_bd.get(ConfiguracionPlataforma, ID_CONFIGURACION)
    if configuracion is None:
        configuracion = ConfiguracionPlataforma(id=ID_CONFIGURACION)
        sesion_bd.add(configuracion)
    configuracion.color = datos.color
    configuracion.actualizado_en = ahora_utc()
    configuracion.actualizado_por_id = administrador.id
    sesion_bd.commit()
    sesion_bd.refresh(configuracion)
    logger.info("Configuración de la plataforma actualizada admin_id=%s color=%s", administrador.id, datos.color.value)
    return ConfiguracionRespuesta.model_validate(configuracion)
