"""Punto de entrada de NovaClass API: aplicación, middlewares, Swagger y routers."""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import obtener_configuracion
from controllers.almacenamiento import r2
from controllers.perfiles.servicio_almacenamiento import RUTA_ARCHIVOS_LOCALES, directorio_media
from controllers.usuarios.servicio_inicializacion import inicializar_administrador
from database.database import SessionLocal
from exceptions.excepcion_aplicacion import registrar_manejadores_excepciones
from routes.aprendizaje import rutas_aprendizaje
from routes.archivos import rutas_archivos_locales
from routes.autenticacion import rutas_autenticacion
from routes.catalogo import rutas_catalogo
from routes.certificados import rutas_certificados
from routes.comunidad import rutas_comunidad
from routes.cursos import rutas_archivos_leccion, rutas_contenido_curso, rutas_cursos
from routes.evaluaciones import rutas_cuestionarios, rutas_entregas, rutas_intentos
from routes.notificaciones import rutas_notificaciones
from routes.perfiles import rutas_perfiles
from routes.plataforma import rutas_configuracion
from routes.reportes import rutas_reportes
from routes.sistema import rutas_salud
from routes.solicitudes import rutas_solicitudes_docente
from routes.usuarios import rutas_cuenta, rutas_usuarios
from utils.logging_utils import configurar_logging
from utils.media import PREFIJO_MEDIA

configuracion = obtener_configuracion()
logger = configurar_logging()

# --------------------------
# Metadatos Swagger
# --------------------------
DESCRIPCION = """
API de **NovaClass**, plataforma de educación online enfocada en la neuropedagogía
de la práctica docente inclusiva.

- Todas las rutas usan el prefijo **/v1**.
- Los errores siempre tienen la forma `{ codigo, mensaje, detalles }`.
- Roles: **Administrador**, **Docente** y **Estudiante**.

**Probar rutas protegidas desde aquí:** ejecuta *Iniciar sesión*, copia `token_acceso`
y pégalo en el botón **Authorize**. El frontend no usa el token: usa las cookies httpOnly.
"""

ETIQUETAS = [
    {"name": "Autenticación", "description": "Registro, sesión y recuperación de contraseña."},
    {"name": "Mi cuenta", "description": "Datos del usuario autenticado y su solicitud para ser docente."},
    {"name": "Perfil", "description": "Perfil con trayectoria docente, redes, foto y portada."},
    {"name": "Catálogo", "description": "Cursos publicados visibles para el usuario según su rol."},
    {"name": "Aprendizaje", "description": "Inscripciones, aula del curso, progreso por lección y certificado."},
    {"name": "Certificados", "description": "Verificación pública de certificados por su código."},
    {"name": "Comunidad", "description": "Comentarios, preguntas y respuestas en cada lección."},
    {"name": "Cursos", "description": "Constructor de cursos: datos, publicación y co-docentes. Docentes y administradores."},
    {"name": "Contenido de cursos", "description": "Módulos y lecciones (texto, video de YouTube y materiales)."},
    {
        "name": "Archivos de lección",
        "description": "Materiales PDF y videos: subida directa al almacenamiento (R2 en producción) y URLs firmadas.",
    },
    {
        "name": "Cuestionarios",
        "description": "Cuestionarios del curso: el docente los arma y el estudiante los presenta y recibe su nota.",
    },
    {"name": "Notificaciones", "description": "Avisos de la campana según el rol de cada persona."},
    {
        "name": "Exámenes escritos",
        "description": "El estudiante entrega texto y archivos Word o PDF; el docente aprueba o desaprueba.",
    },
    {"name": "Configuración", "description": "Apariencia de la plataforma: color principal."},
    {"name": "Reportes", "description": "Avance del curso y alertas tempranas para sus docentes."},
    {"name": "Usuarios", "description": "Gestión de usuarios y roles. Solo administrador."},
    {"name": "Solicitudes de docente", "description": "Aprobar o rechazar solicitudes de rol docente. Solo administrador."},
    {"name": "Sistema", "description": "Estado del servicio y de la base de datos."},
]


@asynccontextmanager
async def ciclo_vida(_: FastAPI):
    """Registra el arranque y la detención de la aplicación."""
    if configuracion.usa_r2:
        r2.validar_configuracion()
    logger.info(
        "Iniciando %s version=%s entorno=%s base=%s almacenamiento=%s",
        configuracion.nombre_aplicacion,
        configuracion.version_aplicacion,
        configuracion.entorno,
        configuracion.descripcion_base_datos,
        "r2" if configuracion.usa_r2 else "local",
    )
    with SessionLocal() as sesion_bd:
        try:
            inicializar_administrador(sesion_bd)
        except Exception:
            # Sin base de datos o sin migraciones el API arranca igual; /v1/salud mostrará el problema.
            logger.exception("No fue posible verificar el administrador inicial. ¿Ejecutaste `alembic upgrade head`?")
    yield
    logger.info("Aplicación detenida")


app = FastAPI(
    title=configuracion.nombre_aplicacion,
    description=DESCRIPCION,
    version=configuracion.version_aplicacion,
    openapi_tags=ETIQUETAS,
    # Swagger y ReDoc se ocultan en producción.
    docs_url=None if configuracion.es_produccion else "/docs",
    redoc_url=None if configuracion.es_produccion else "/redoc",
    openapi_url=None if configuracion.es_produccion else "/openapi.json",
    swagger_ui_parameters={"persistAuthorization": True, "displayRequestDuration": True},
    lifespan=ciclo_vida,
)

registrar_manejadores_excepciones(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=configuracion.lista_cors_origenes,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def registrar_peticiones(request: Request, call_next):
    """Registra método, ruta, estado y duración de cada petición."""
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    duracion_ms = (time.perf_counter() - inicio) * 1000
    logger.info(
        "%s %s estado=%s duracion_ms=%.1f",
        request.method,
        request.url.path,
        respuesta.status_code,
        duracion_ms,
    )
    return respuesta


# --------------------------
# Routers
# --------------------------
PREFIJO_API = "/v1"
app.include_router(rutas_autenticacion.router, prefix=f"{PREFIJO_API}/autenticacion", tags=["Autenticación"])
app.include_router(rutas_cuenta.router, prefix=f"{PREFIJO_API}/cuenta", tags=["Mi cuenta"])
app.include_router(rutas_perfiles.router_cuenta, prefix=f"{PREFIJO_API}/cuenta", tags=["Perfil"])
app.include_router(rutas_perfiles.router_publico, prefix=f"{PREFIJO_API}/perfiles", tags=["Perfil"])
app.include_router(rutas_catalogo.router, prefix=f"{PREFIJO_API}/catalogo", tags=["Catálogo"])
app.include_router(rutas_aprendizaje.router, prefix=f"{PREFIJO_API}/aprendizaje", tags=["Aprendizaje"])
app.include_router(rutas_certificados.router, prefix=f"{PREFIJO_API}/certificados", tags=["Certificados"])
app.include_router(rutas_comunidad.router, prefix=f"{PREFIJO_API}/comunidad", tags=["Comunidad"])
app.include_router(rutas_cursos.router, prefix=f"{PREFIJO_API}/cursos", tags=["Cursos"])
app.include_router(rutas_contenido_curso.router, prefix=f"{PREFIJO_API}/cursos", tags=["Contenido de cursos"])
app.include_router(rutas_archivos_leccion.router_docente, prefix=f"{PREFIJO_API}/cursos", tags=["Archivos de lección"])
app.include_router(
    rutas_archivos_leccion.router_ver, prefix=f"{PREFIJO_API}/archivos-leccion", tags=["Archivos de lección"]
)
app.include_router(rutas_cuestionarios.router, prefix=f"{PREFIJO_API}/cursos", tags=["Cuestionarios"])
app.include_router(rutas_intentos.router, prefix=f"{PREFIJO_API}/aprendizaje", tags=["Cuestionarios"])
app.include_router(rutas_entregas.router_estudiante, prefix=f"{PREFIJO_API}/aprendizaje", tags=["Exámenes escritos"])
app.include_router(rutas_entregas.router_docente, prefix=f"{PREFIJO_API}/cursos", tags=["Exámenes escritos"])
app.include_router(rutas_entregas.router_archivos, prefix=f"{PREFIJO_API}/entregas", tags=["Exámenes escritos"])
app.include_router(rutas_configuracion.router, prefix=f"{PREFIJO_API}/configuracion", tags=["Configuración"])
app.include_router(rutas_reportes.router, prefix=f"{PREFIJO_API}/cursos", tags=["Reportes"])
app.include_router(rutas_notificaciones.router, prefix=f"{PREFIJO_API}/notificaciones", tags=["Notificaciones"])
app.include_router(rutas_usuarios.router, prefix=f"{PREFIJO_API}/usuarios", tags=["Usuarios"])
app.include_router(
    rutas_solicitudes_docente.router, prefix=f"{PREFIJO_API}/solicitudes-docente", tags=["Solicitudes de docente"]
)
app.include_router(rutas_salud.router, prefix=PREFIJO_API, tags=["Sistema"])

# Archivos en disco: solo en modo local. Con R2 las imágenes salen del bucket público y los
# archivos privados de URLs firmadas, así que el backend no sirve archivos.
if not configuracion.usa_r2:
    app.include_router(rutas_archivos_locales.router, prefix=RUTA_ARCHIVOS_LOCALES, tags=["Archivos locales"])
    app.mount(PREFIJO_MEDIA, StaticFiles(directory=directorio_media()), name="media")
