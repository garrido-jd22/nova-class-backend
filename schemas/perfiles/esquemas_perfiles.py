"""Contratos del perfil: lo que cada persona edita de sí misma y lo que ven los demás."""

import uuid
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from models.autenticacion.usuario import RolUsuario
from models.perfiles.datos_perfil import RedSocial
from schemas.cursos.esquemas_cursos import CursoCatalogo, UrlRecurso, limpiar_texto

AnioPasado = Annotated[int, Field(ge=1950, le=2100)]
Texto150 = Annotated[str, Field(min_length=2, max_length=150), AfterValidator(limpiar_texto)]


def _no_futuro(anio: int | None) -> int | None:
    if anio is not None and anio > date.today().year:
        raise ValueError("El año no puede ser futuro.")
    return anio


Anio = Annotated[AnioPasado | None, AfterValidator(_no_futuro)]


# --------------------------
# Entradas
# --------------------------
class FormacionEntrada(BaseModel):
    titulo: Texto150 = Field(examples=["Licenciatura en Educación Especial"])
    institucion: Texto150 = Field(examples=["Universidad Pedagógica Nacional"])
    anio: Anio = Field(default=None, examples=[2015])


class CertificacionEntrada(BaseModel):
    nombre: Texto150 = Field(examples=["Diseño Universal para el Aprendizaje"])
    entidad: Texto150 = Field(examples=["CAST"])
    anio: Anio = None
    url: UrlRecurso | None = Field(default=None, description="Enlace para verificar la certificación.")


class ExperienciaEntrada(BaseModel):
    cargo: Texto150 = Field(examples=["Docente de apoyo pedagógico"])
    institucion: Texto150 = Field(examples=["Colegio Distrital Nueva Esperanza"])
    anio_inicio: Annotated[AnioPasado, AfterValidator(_no_futuro)] = Field(examples=[2018])
    anio_fin: Anio = Field(default=None, description="Vacío si sigue en el cargo.")
    descripcion: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def validar_periodo(self) -> "ExperienciaEntrada":
        if self.anio_fin is not None and self.anio_fin < self.anio_inicio:
            raise ValueError("El año de fin no puede ser anterior al de inicio.")
        return self


class RedSocialEntrada(BaseModel):
    red: RedSocial
    url: UrlRecurso = Field(examples=["https://www.linkedin.com/in/usuario"])


class SolicitudActualizarPerfil(BaseModel):
    """Perfil completo: las listas reemplazan a las guardadas."""

    nombres: str = Field(min_length=1, max_length=120)
    apellidos: str = Field(default="", max_length=120)
    titular: str = Field(
        default="", max_length=150, description="Frase corta bajo el nombre.", examples=["Docente de educación inclusiva"]
    )
    descripcion: str = Field(default="", max_length=3000)
    anios_experiencia: int | None = Field(default=None, ge=0, le=70, description="Años de experiencia como docente.")
    formacion: list[FormacionEntrada] = Field(default_factory=list, max_length=20)
    certificaciones: list[CertificacionEntrada] = Field(default_factory=list, max_length=30)
    experiencia: list[ExperienciaEntrada] = Field(default_factory=list, max_length=20)
    redes: list[RedSocialEntrada] = Field(default_factory=list, max_length=len(RedSocial))

    @field_validator("nombres", "apellidos", "titular", "descripcion")
    @classmethod
    def recortar(cls, valor: str) -> str:
        return valor.strip()

    @field_validator("redes")
    @classmethod
    def redes_sin_repetir(cls, redes: list[RedSocialEntrada]) -> list[RedSocialEntrada]:
        if len({red.red for red in redes}) != len(redes):
            raise ValueError("Cada red social va una sola vez.")
        return redes


# --------------------------
# Respuestas
# --------------------------
class FormacionRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    institucion: str
    anio: int | None


class CertificacionRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nombre: str
    entidad: str
    anio: int | None
    url: str | None


class ExperienciaRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cargo: str
    institucion: str
    anio_inicio: int
    anio_fin: int | None
    descripcion: str


class RedSocialRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    red: RedSocial
    url: str


class PerfilPublico(BaseModel):
    """Lo que ven los demás. No incluye el correo."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nombres: str
    apellidos: str
    nombre_completo: str
    rol: RolUsuario
    titular: str
    descripcion: str
    anios_experiencia: int | None
    foto_url: str | None
    portada_url: str | None
    formacion: list[FormacionRespuesta]
    certificaciones: list[CertificacionRespuesta]
    experiencia: list[ExperienciaRespuesta]
    redes: list[RedSocialRespuesta]
    cursos: list[CursoCatalogo] = Field(default_factory=list, description="Cursos publicados que puedes ver.")


class MiPerfil(PerfilPublico):
    """Mi propio perfil, con el correo."""

    correo: str
