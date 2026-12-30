"""Modelos SQLAlchemy por dominio.

Importa aquí cada módulo de modelos nuevo para que Alembic lo detecte en `--autogenerate`.

Regla de relaciones: las llaves foráneas solo apuntan "hacia arriba"
(recurso y archivo de lección → lección → módulo → curso → usuario;
progreso → inscripción → curso/usuario y progreso → lección;
opción → pregunta → cuestionario → lección; respuesta → intento → cuestionario/inscripción;
archivo → entrega de examen → lección/inscripción;
formación, certificación, experiencia y red social → usuario;
certificado → usuario/curso;
mensaje → lección/curso/usuario y respuesta → mensaje raíz;
configuración de la plataforma → usuario que la editó; notificación → usuario). Ninguna tabla padre guarda una
referencia a sus hijas, así que no hay ciclos entre tablas.
"""

from database.database import Base
from models.autenticacion import DesafioOtp, RegistroPendiente, RolUsuario, SesionUsuario, TokenRecuperacion, Usuario
from models.comunidad import MensajeLeccion, TipoMensaje
from models.cursos import (
    ArchivoLeccion,
    AudienciaCurso,
    CoDocenteCurso,
    Curso,
    EstadoCurso,
    Leccion,
    ModoRuta,
    ModuloCurso,
    RecursoLeccion,
    TipoArchivoLeccion,
    TipoLeccion,
)
from models.evaluaciones import (
    ArchivoEntrega,
    Cuestionario,
    EntregaExamen,
    EstadoEntrega,
    IntentoCuestionario,
    OpcionPregunta,
    PreguntaCuestionario,
    RespuestaIntento,
    TipoPregunta,
)
from models.notificaciones import Notificacion, TipoNotificacion
from models.perfiles import (
    CertificacionUsuario,
    ExperienciaUsuario,
    FormacionUsuario,
    RedSocial,
    RedSocialUsuario,
)
from models.plataforma import ColorMarca, ConfiguracionPlataforma
from models.seguimiento import Certificado, Inscripcion, ProgresoLeccion
from models.usuarios import EstadoSolicitud, SolicitudDocente

__all__ = [
    "ArchivoEntrega",
    "ArchivoLeccion",
    "AudienciaCurso",
    "Base",
    "CertificacionUsuario",
    "Certificado",
    "ColorMarca",
    "ConfiguracionPlataforma",
    "CoDocenteCurso",
    "Cuestionario",
    "Curso",
    "DesafioOtp",
    "EntregaExamen",
    "EstadoEntrega",
    "EstadoCurso",
    "EstadoSolicitud",
    "ExperienciaUsuario",
    "FormacionUsuario",
    "Inscripcion",
    "IntentoCuestionario",
    "Leccion",
    "MensajeLeccion",
    "Notificacion",
    "ModoRuta",
    "ModuloCurso",
    "OpcionPregunta",
    "PreguntaCuestionario",
    "ProgresoLeccion",
    "RegistroPendiente",
    "RecursoLeccion",
    "RedSocial",
    "RedSocialUsuario",
    "RespuestaIntento",
    "RolUsuario",
    "SesionUsuario",
    "SolicitudDocente",
    "TipoArchivoLeccion",
    "TipoLeccion",
    "TipoMensaje",
    "TipoNotificacion",
    "TipoPregunta",
    "TokenRecuperacion",
    "Usuario",
]
