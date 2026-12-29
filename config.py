"""Configuración central de la aplicación, leída desde variables de entorno y `.env`."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ_PROYECTO = Path(__file__).resolve().parent


class Configuracion(BaseSettings):
    """Valores de configuración. Las variables del proceso tienen prioridad sobre `.env`."""

    model_config = SettingsConfigDict(
        env_file=RAIZ_PROYECTO / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Aplicación
    nombre_aplicacion: str = Field(default="NovaClass API", alias="NOMBRE_APLICACION")
    version_aplicacion: str = Field(default="0.1.0", alias="VERSION_APLICACION")
    entorno: str = Field(default="local", alias="ENTORNO", description="local, pruebas o produccion.")

    # PostgreSQL
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_puerto: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_usuario: str = Field(default="novaclass", alias="POSTGRES_USER")
    postgres_contrasena: str = Field(default="novaclass", alias="POSTGRES_PASSWORD")
    postgres_base_datos: str = Field(default="novaclass", alias="POSTGRES_DB")
    postgres_tiempo_conexion: int = Field(default=10, ge=1, alias="POSTGRES_CONNECT_TIMEOUT")

    # Sesión (JWT en cookies httpOnly)
    jwt_secreto: str = Field(default="cambia-este-secreto-en-produccion", min_length=16, alias="JWT_SECRETO")
    jwt_algoritmo: str = Field(default="HS256", alias="JWT_ALGORITMO")
    minutos_token_acceso: int = Field(default=15, ge=1, alias="MINUTOS_TOKEN_ACCESO")
    dias_token_refresco: int = Field(default=7, ge=1, alias="DIAS_TOKEN_REFRESCO")
    cookie_segura: bool = Field(default=False, alias="COOKIE_SEGURA", description="True en producción (solo HTTPS).")
    cookie_dominio: str | None = Field(default=None, alias="COOKIE_DOMINIO")

    # Administrador inicial: se crea al arrancar si todavía no existe ningún administrador.
    admin_correo: str | None = Field(default=None, alias="ADMIN_CORREO")
    admin_contrasena: str | None = Field(default=None, alias="ADMIN_CONTRASENA")
    admin_nombres: str = Field(default="Administrador", alias="ADMIN_NOMBRES")

    # Frontend: se usa para construir los enlaces de los correos.
    url_frontend: str = Field(default="http://localhost:3000", alias="URL_FRONTEND")
    # URL pública de este backend, para armar las direcciones de las imágenes subidas.
    url_backend: str = Field(default="http://localhost:8000", alias="URL_BACKEND")

    # Archivos subidos (fotos de perfil y portadas). Por ahora en disco; más adelante S3.
    directorio_media: str = Field(default="media", alias="DIRECTORIO_MEDIA")
    # Archivos privados (entregas de exámenes): nunca se publican, se descargan con permiso.
    directorio_privado: str = Field(default="privado", alias="DIRECTORIO_PRIVADO")
    megas_maximos_adjunto: int = Field(default=10, ge=1, le=50, alias="MEGAS_MAXIMOS_ADJUNTO")
    megas_maximos_imagen: int = Field(default=5, ge=1, le=20, alias="MEGAS_MAXIMOS_IMAGEN")

    # Recuperación de contraseña
    minutos_token_recuperacion: int = Field(default=30, ge=5, alias="MINUTOS_TOKEN_RECUPERACION")

    # Correo SMTP. Sin SMTP_SERVER los correos no se envían: en entorno local se escriben en el log.
    smtp_servidor: str | None = Field(default=None, alias="SMTP_SERVER")
    smtp_puerto: int = Field(default=465, alias="SMTP_PORT")
    smtp_usuario: str | None = Field(default=None, alias="SMTP_USER")
    smtp_contrasena: str | None = Field(default=None, alias="SMTP_PASS")
    smtp_remitente: str | None = Field(default=None, alias="SMTP_FROM")
    smtp_nombre_remitente: str = Field(default="NovaClass", alias="SMTP_NOMBRE_REMITENTE")
    smtp_modo_seguridad: str = Field(
        default="tls", alias="SMTP_MODO_SEGURIDAD", description="tls (puerto 465) o starttls (puerto 587)."
    )
    smtp_tiempo_espera: float = Field(default=30, gt=0, alias="SMTP_TIEMPO_ESPERA_SEGUNDOS")

    # CORS: orígenes separados por coma, con esquema y sin barra final.
    cors_origenes: str = Field(default="http://localhost:3000", alias="CORS_ORIGENES")

    @computed_field
    @property
    def url_base_datos(self) -> str:
        """URL de conexión de SQLAlchemy con el driver psycopg 3."""
        return str(
            PostgresDsn.build(
                scheme="postgresql+psycopg",
                username=self.postgres_usuario,
                password=self.postgres_contrasena,
                host=self.postgres_host,
                port=self.postgres_puerto,
                path=self.postgres_base_datos,
            )
        )

    @property
    def lista_cors_origenes(self) -> list[str]:
        """Orígenes CORS como lista limpia."""
        return [origen.strip().rstrip("/") for origen in self.cors_origenes.split(",") if origen.strip()]

    @property
    def smtp_configurado(self) -> bool:
        return bool(self.smtp_servidor and self.smtp_usuario and self.smtp_contrasena and self.smtp_remitente)

    @property
    def url_frontend_limpia(self) -> str:
        return self.url_frontend.strip().rstrip("/")

    @property
    def url_backend_limpia(self) -> str:
        return self.url_backend.strip().rstrip("/")

    @property
    def es_produccion(self) -> bool:
        return self.entorno.lower() == "produccion"


@lru_cache
def obtener_configuracion() -> Configuracion:
    """Devuelve una única instancia de configuración por proceso."""
    return Configuracion()
