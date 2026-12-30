# NovaClass · Backend

API de NovaClass construida con **FastAPI**, **SQLAlchemy 2**, **PostgreSQL** (driver psycopg 3) y **Alembic**. La documentación interactiva (Swagger) se genera sola a partir de las rutas y los esquemas.

## Requisitos

- Python 3.12 o superior.
- Docker Desktop (para PostgreSQL local) o un PostgreSQL 15+ instalado.

## Instalación (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

## Base de datos local con Docker

```powershell
docker compose -f docker-compose.local.yml up -d
alembic upgrade head
```

`docker compose -f docker-compose.local.yml down` detiene el contenedor y conserva los datos; con `-v` también borra el volumen.

## Ejecutar

```powershell
uvicorn main:app --reload --port 8000
```

| URL | Qué es |
|---|---|
| http://localhost:8000/docs | Swagger UI |
| http://localhost:8000/redoc | ReDoc |
| http://localhost:8000/v1/salud | Estado del API y de la base de datos |

Swagger y ReDoc se desactivan automáticamente con `ENTORNO=produccion`.

## Autenticación y roles

- Roles: `administrador`, `docente`, `estudiante` y `padre`. El registro público crea estudiantes, o padres si se envía `tipo_cuenta: "padre"`. Los padres usan la plataforma igual que los estudiantes: ven el catálogo, se inscriben y pueden pedir ser docentes.
- **Registro con código al correo:** `POST /v1/autenticacion/registro` responde **202** con `id_registro` y envía un código de 5 dígitos; la cuenta **todavía no existe**. Se crea (y se inicia la sesión) con `POST /registro/confirmar` (`id_registro` + `codigo`), lo que prueba que el correo existe y es de quien se registra. `POST /registro/reenviar` pide otro código (mismos límites que el OTP). Los datos esperan en `registro_pendiente` con la contraseña ya en hash.
- **Contraseña segura:** mínimo 8 caracteres, con mayúscula, minúscula, número y carácter especial. Aplica al registro, al cambio y al restablecimiento, y a las cuentas que crea el administrador. Las contraseñas anteriores siguen sirviendo para iniciar sesión.
- **Con Google:** `POST /v1/autenticacion/google` recibe el ID token del botón de Google (Google Identity Services) y lo verifica con Google (`google-auth`): firma, vencimiento, que sea para `GOOGLE_CLIENT_ID` y que el correo esté verificado. Si ya hay una cuenta con ese correo, inicia su sesión y la vincula (`usuario.google_sub`, migración `0018`), conservando su rol y levantando un bloqueo por intentos fallidos. Si no existe, la crea como estudiante (o padre con `tipo_cuenta: "padre"`) sin pedir el código del correo, porque Google ya lo verificó; su contraseña es aleatoria y puede definir una con *¿Olvidaste tu contraseña?*. Sin `GOOGLE_CLIENT_ID` responde 503.
- Para ser docente, el estudiante lo pide en `POST /v1/cuenta/solicitud-docente`; el administrador la aprueba o rechaza en `/v1/solicitudes-docente/{id}/aprobar|rechazar` (también puede cambiar el rol directamente con `PATCH /v1/usuarios/{id}`).
- Al arrancar se crea el administrador de `ADMIN_CORREO` / `ADMIN_CONTRASENA` si todavía no hay ninguno. Cambia esa contraseña en `.env`.
- Contraseñas con Argon2. La sesión usa un JWT de acceso corto (`nc_acceso`, 15 min) y un token de refresco rotatorio (`nc_refresco`, 7 días), ambos en cookies httpOnly. En la base solo se guarda el hash del token de refresco.
- **Bloqueo con código OTP (como notify-service):** tras 5 contraseñas incorrectas la cuenta se bloquea y se envía al correo un código de 5 dígitos. Mientras siga bloqueada, `iniciar-sesion` responde **202** con `id_desafio` y no evalúa la contraseña. El código se valida en `POST /v1/autenticacion/otp/verificar` (vence en 5 min, 5 intentos) y se pide otro en `/otp/reenviar` (60 s entre envíos, máximo 3 por hora). Solo se guarda su HMAC. Restablecer la contraseña también desbloquea la cuenta.
- Proteger una ruta: `Depends(obtener_usuario_actual)` o `Depends(requerir_roles(RolUsuario.DOCENTE, ...))`.
- **Swagger:** ejecuta *Iniciar sesión*, copia `token_acceso` y pégalo en **Authorize**.
- **Producción:** `COOKIE_SEGURA=True`, un `JWT_SECRETO` largo y, si front y back están en subdominios distintos, `COOKIE_DOMINIO=.tudominio.com`.

## Correos (SMTP)

Igual que en notify-service: `aiosmtplib` con TLS (puerto 465) o STARTTLS (587), plantilla HTML con Jinja2 en `utils/static/correos/aviso.html` y un reintento ante fallos transitorios. Los correos se envían en segundo plano (`BackgroundTasks`), así que nunca hacen esperar la respuesta.

| Correo | Cuándo |
|---|---|
| Código de desbloqueo (OTP) | Al 5.º intento fallido de inicio de sesión, y al pedir otro código |
| Restablecer contraseña | `POST /v1/autenticacion/recuperar-contrasena` (enlace de un solo uso, vence en `MINUTOS_TOKEN_RECUPERACION`) |
| Contraseña cambiada | Al restablecerla (además se cierran todas las sesiones) |
| Nueva solicitud de docente | A cada administrador activo |
| Solicitud aprobada o rechazada | A quien la pidió, con el comentario del administrador |
| Co-docente agregado | A la persona agregada al curso |

Configúralo con `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` y `SMTP_MODO_SEGURIDAD`. **Sin `SMTP_SERVER`, en local los correos no se envían: se escriben en la consola de uvicorn**, así puedes copiar el enlace de recuperación mientras pruebas. `URL_FRONTEND` define el dominio de los enlaces.

**Gmail:** `SMTP_SERVER=smtp.gmail.com`, `SMTP_PORT=465`, `SMTP_MODO_SEGURIDAD=tls`, `SMTP_USER` y `SMTP_FROM` con tu correo, y en `SMTP_PASS` una **contraseña de aplicación** de 16 caracteres (Cuenta de Google → Seguridad → Verificación en dos pasos → Contraseñas de aplicación). Gmail rechaza la contraseña normal de la cuenta.

## Cursos

- Un docente (o administrador) crea cursos; nacen como **borrador** y se publican con `POST /v1/cursos/{id}/publicar` (requiere al menos un elemento, y cada cuestionario debe tener preguntas).
- Estructura: curso → módulos → elementos. Cada elemento (`leccion`) tiene un `tipo`, que se elige al crearlo y no cambia:
  - `leccion`: texto, un video de YouTube opcional (`youtube.com` o `youtu.be`), materiales PDF y videos subidos (ver *Archivos y almacenamiento*) y enlaces externos.
  - `cuestionario`: preguntas que se corrigen solas (ver abajo).
  - `examen_escrito`: instrucciones en `contenido` y `adjuntos_obligatorios` (si la entrega debe llevar archivos).
- **Portada:** `PUT` y `DELETE /v1/cursos/{id}/portada` (`multipart/form-data`, campo `archivo`, JPG/PNG/WebP). Se recorta a 1280×720 y se guarda en WebP. Sin portada, el frontend muestra las iniciales del curso.
- **Co-docentes:** el propietario agrega docentes por correo; pueden editar todo menos borrar el curso o gestionar co-docentes.
- **Audiencia:** `docentes`, `estudiantes` o `todos`. El catálogo (`/v1/catalogo`) muestra a cada rol solo lo que le corresponde.
- **Modo de ruta:** `libre` (cualquier orden) o `secuencial` (cada lección se abre al completar la anterior).
- Las operaciones de contenido devuelven el curso completo actualizado.

## Aprendizaje (inscripción y progreso)

- `POST /v1/aprendizaje/cursos/{id}` inscribe al usuario si el curso está publicado y su audiencia incluye su rol. El propietario y los co-docentes no se inscriben en su propio curso.
- `GET /v1/aprendizaje/cursos/{id}` es el aula: lecciones con contenido y el progreso. En modo secuencial, las lecciones bloqueadas solo traen el título.
- `PUT` / `DELETE /v1/aprendizaje/cursos/{id}/lecciones/{leccion_id}/completada` marca o desmarca una lección.
- El porcentaje se calcula al vuelo contra las lecciones actuales: si el docente agrega lecciones, el avance se ajusta solo.
- Si el curso se despublica, sale de "Mi aprendizaje" hasta que se vuelva a publicar; el avance se conserva.

## Cuestionarios

- El cuestionario es un elemento propio del contenido (tipo `cuestionario`), separado de las lecciones con video. La migración `0015` separó los cuestionarios que estaban dentro de una lección: si la lección tenía texto, video o materiales, el cuestionario pasó a un elemento nuevo justo después, y quien ya la había completado lo conserva completado.
- Preguntas de **opción única**, **opción múltiple** y **verdadero o falso** (de 1 a 50 preguntas, de 2 a 8 opciones). El docente fija la nota mínima (%), los intentos (o ilimitados) y si al terminar se muestran las respuestas correctas con su explicación.
- Docente: `GET`, `PUT` (crea o reemplaza todo) y `DELETE /v1/cursos/{id}/lecciones/{leccion_id}/cuestionario`, y `GET .../cuestionario/resultados` con la mejor nota de cada estudiante.
- Estudiante: `GET /v1/aprendizaje/cursos/{id}/lecciones/{leccion_id}/cuestionario` (sin las respuestas) y `POST .../cuestionario/intentos`.
- La nota es el porcentaje de preguntas acertadas; en opción múltiple cuenta solo si se marcan exactamente las correctas. Al aprobar, la lección queda completada (y en ruta secuencial se abre la siguiente). Una lección con cuestionario no se puede marcar a mano.
- Si el docente cambia las preguntas, los intentos anteriores conservan su nota.

## Exámenes escritos

- El estudiante entrega en `POST /v1/aprendizaje/cursos/{id}/lecciones/{leccion_id}/entregas` (`multipart/form-data`: `texto` y hasta 5 `archivos` `.pdf`, `.doc` o `.docx` de hasta `MEGAS_MAXIMOS_ADJUNTO` MB). Se revisa el contenido real de cada archivo, no solo su extensión.
- Mientras una entrega espera revisión no se puede enviar otra. Si el docente la desaprueba, el estudiante ve el comentario y puede volver a entregar. El examen se completa solo cuando el docente aprueba; no se marca a mano.
- Docente: `GET /v1/cursos/{id}/entregas?estado=pendiente` y `POST /v1/cursos/{id}/entregas/{entrega_id}/revision` (`aprobada` y `comentario`, obligatorio al desaprobar).
- Los archivos van a la zona privada del almacenamiento. El frontend pide `GET /v1/entregas/archivos/{id}/url` (URL firmada de descarga) y luego la descarga; solo el estudiante que los subió y los docentes del curso. `GET /v1/entregas/archivos/{id}` sigue funcionando (en R2 redirige a la URL firmada). Se borran al borrar el examen, el módulo, el curso o la inscripción.

## Archivos y almacenamiento

Todo archivo pasa por `controllers/perfiles/servicio_almacenamiento.py`, que según `ALMACENAMIENTO` usa disco (`local`, desarrollo) o **Cloudflare R2** (`r2`, producción). La base solo guarda la clave (`carpeta/uuid.ext`).

| Zona | Qué guarda | Local | R2 |
|---|---|---|---|
| Pública | Fotos de perfil y portadas | `DIRECTORIO_MEDIA`, servida en `/media` | Bucket `R2_BUCKET_PUBLICO`, servido por `R2_URL_PUBLICA` |
| Privada | Materiales PDF, videos y entregas | `DIRECTORIO_PRIVADO` | Bucket `R2_BUCKET_PRIVADO`, solo con URLs firmadas que vencen |

**Materiales PDF y videos de una lección** (tabla `archivo_leccion`, migración `0017`):

1. `POST /v1/cursos/{id}/lecciones/{leccion_id}/archivos` con `tipo` (`material` o `video`), `titulo`, `nombre`, `tipo_mime` y `tamano_bytes`. Valida formato (PDF; MP4 o WebM) y peso (`MEGAS_MAXIMOS_MATERIAL`, `MEGAS_MAXIMOS_VIDEO`) y devuelve una URL firmada.
2. El navegador sube el archivo con `PUT` a esa URL. En producción va **directo a R2**: un video de 500 MB no pasa por Render.
3. `POST .../archivos/{archivo_id}/confirmar` revisa que llegó completo y que sus primeros bytes son del tipo declarado; si no, lo borra.
4. `GET /v1/archivos-leccion/{id}/url` da una URL firmada `inline` para verlo dentro de NovaClass (inscritos, docentes del curso y administradores). `DELETE .../archivos/{archivo_id}` lo elimina.

En local, las URLs firmadas apuntan a `/v1/archivos/local/{token}` (un JWT corto con la clave y el permiso) y el backend sirve el archivo con soporte de `Range`, así el video se puede adelantar. El frontend no nota la diferencia. Al arrancar con `ALMACENAMIENTO=r2` se revisa que estén todas las variables `R2_*`.

## Despliegue

Vercel (frontend) + Render (este backend, con `Dockerfile` y `render.yaml`) + Neon (PostgreSQL, `DATABASE_URL`) + Cloudflare R2 (archivos). El paso a paso está en [DESPLIEGUE.md](DESPLIEGUE.md).

## Notificaciones

- `GET /v1/notificaciones` (las más recientes y el total sin leer), `POST /v1/notificaciones/{id}/leida` y `POST /v1/notificaciones/leidas`.
- **Administrador:** solo cuando un estudiante o padre pide ser docente.
- **Estudiante y padre:** cursos nuevos para su rol, contenido nuevo en sus cursos (un aviso por día), la revisión de sus exámenes y un recordatorio semanal de cada curso sin terminar y sin actividad en 7 días.
- **Docente:** lo mismo, y de sus cursos: cuando pasan de 10 inscritos (y de 25, 50, 100…), quién aprobó el curso, quién no aprobó un cuestionario y qué entregas esperan revisión.
- `clave` evita avisos repetidos (por ejemplo, un solo "curso nuevo" por curso). Los recordatorios se crean al consultar la campana, sin tareas programadas.

## Perfil de usuario

- `GET` y `PUT /v1/cuenta/perfil`: nombre, titular, descripción, años de experiencia docente, formación académica, certificaciones, experiencia y redes sociales. Las listas se guardan completas (lo que no se envía se borra).
- `PUT` y `DELETE /v1/cuenta/perfil/foto` y `/v1/cuenta/perfil/portada`: subida `multipart/form-data` en el campo `archivo` (JPG, PNG o WebP, hasta `MEGAS_MAXIMOS_IMAGEN`). Con Pillow se corrige la orientación, se recorta (foto 400×400, portada 1500×500), se guarda en WebP y se descartan los metadatos (EXIF, GPS).
- `GET /v1/perfiles/{id}`: perfil público de docentes y administradores, con sus cursos publicados. El de un estudiante solo lo ven él mismo y los administradores.
- Las imágenes se guardan en `DIRECTORIO_MEDIA` (por defecto `media/`) y se sirven en `/media`. `URL_BACKEND` arma las direcciones completas. Más adelante se puede cambiar por S3 sin tocar las rutas.

## Certificados

- Cuando el estudiante completa todas las lecciones (y aprueba sus cuestionarios), `POST /v1/aprendizaje/cursos/{id}/certificado` emite el certificado (201) o devuelve el que ya tenía (200), y le envía un correo con el enlace. Si falta alguna lección responde 409 `CURSO_SIN_TERMINAR`.
- `GET /v1/aprendizaje/certificados` lista los del estudiante.
- `GET /v1/certificados/{codigo}` es público: cualquiera verifica un certificado con su código (`NC-XXXX-XXXX`).
- El certificado guarda una copia del nombre, el curso y los docentes, así no cambia si luego se editan o se borra el curso.

## Comunidad (conversación de cada lección)

- `GET` y `POST /v1/comunidad/cursos/{id}/lecciones/{leccion_id}/mensajes`: comentarios y preguntas de la lección, los más recientes primero, con sus respuestas. Participan quienes están inscritos en el curso publicado, sus docentes y el administrador.
- `POST /v1/comunidad/mensajes/{id}/respuestas`: responde un mensaje. Las respuestas tienen un solo nivel: responder a una respuesta la agrega al mismo hilo.
- `PUT /v1/comunidad/mensajes/{id}` edita (solo el autor) y `DELETE` borra (el autor, un docente del curso o el administrador). Borrar un mensaje raíz borra sus respuestas.
- `PUT /v1/comunidad/mensajes/{id}/destacada`: un docente del curso o quien preguntó marca la respuesta correcta; solo hay una por pregunta y la pregunta queda "resuelta".
- `GET /v1/comunidad/preguntas-pendientes`: preguntas de los cursos que enseño sin respuesta destacada ni respuesta de un docente.

## Reportes y alertas tempranas

- `GET /v1/cursos/{id}/reporte`, para quien puede editar el curso: resumen (inscritos, activos en 7 días, completaron, certificados, avance promedio, preguntas sin responder), porcentaje que completó cada lección, resultados de cada cuestionario con el acierto por pregunta, y la lista de estudiantes.
- **Alertas tempranas:** un estudiante es `inactivo` si no ha terminado y lleva 14 días o más sin actividad; una pregunta es `dificil` si tiene al menos 3 respuestas y menos del 50 % de acierto. Una respuesta es correcta cuando marca exactamente las opciones correctas.
- Los umbrales están al inicio de `controllers/reportes/servicio_reportes.py`.

## Apariencia

- `GET /v1/configuracion` (pública): color principal de la plataforma (`azul` si nunca se cambió).
- `PUT /v1/configuracion` (administrador): lo cambia. Colores: `azul`, `indigo`, `violeta`, `turquesa`, `esmeralda`; sus tonos están en el frontend.
- El nombre y el lema de la plataforma son fijos. Se guarda en una sola fila de `configuracion_plataforma` (migraciones `0011` y `0012`).

## Relaciones entre tablas

Las llaves foráneas solo apuntan hacia arriba, sin ciclos:

```text
usuario ◄── sesion_usuario, token_recuperacion, desafio_otp, solicitud_docente (usuario_id, revisada_por_id)
usuario ◄── curso (propietario_id) ◄── co_docente_curso ──► usuario
                 curso ◄── modulo_curso ◄── leccion ◄── recurso_leccion
usuario, curso ◄── inscripcion ◄── progreso_leccion ──► leccion
                 leccion ◄── cuestionario ◄── pregunta_cuestionario ◄── opcion_pregunta
     leccion, inscripcion ◄── entrega_examen ◄── archivo_entrega   (revisado_por_id ──► usuario)
     cuestionario, inscripcion ◄── intento_cuestionario ◄── respuesta_intento ──► opcion_pregunta
usuario ◄── formacion_usuario, certificacion_usuario, experiencia_usuario, red_social_usuario
usuario, curso ◄── certificado
curso, leccion, usuario ◄── mensaje_leccion ◄── mensaje_leccion (padre_id: respuestas de un solo nivel)
usuario ◄── configuracion_plataforma (actualizado_por_id)
usuario ◄── notificacion
registro_pendiente (sin llaves: se borra al confirmar el registro)
```

`usuario` no guarda referencias a nada; los borrados en cascada van siempre del padre hacia sus hijos.

## Pruebas

```powershell
pip install -r requirements-dev.txt
pytest
```

Las pruebas usan una base SQLite en memoria, así que no necesitan PostgreSQL. Las de R2 usan un S3 simulado (`moto`), sin conexión a Cloudflare.

## Migraciones

```powershell
alembic revision --autogenerate -m "descripcion del cambio"
alembic upgrade head
```

Cada módulo de modelos nuevo se importa en `models/__init__.py` para que Alembic lo detecte.

Migraciones recientes: `0013` registro pendiente (código al registrarse), `0014` portada del curso, `0015` tipos de contenido y exámenes escritos (separa los cuestionarios), `0016` notificaciones, `0017` archivos de lección (PDF y videos), `0018` inicio con Google.

La migración `0009` agrega el valor `padre` al enum `rol_usuario` con `ALTER TYPE`; PostgreSQL no permite quitar valores de un enum, así que su `downgrade` pasa los padres a estudiantes y recrea el tipo. La `0010` borra las tablas `codigo_familiar` y `vinculo_familiar` si una versión anterior de la `0009` las creó.

## Estructura

```text
├── main.py                 App, Swagger, CORS, middleware de logs y routers
├── config.py               Configuración con pydantic-settings (.env)
├── database/database.py    Engine PostgreSQL, SessionLocal, Base y get_db
├── models/                 Modelos SQLAlchemy por dominio
├── schemas/<dominio>/      Contratos Pydantic de entrada y respuesta
│   └── errores/            RespuestaError y respuestas_error() para Swagger
├── routes/<dominio>/       rutas_*.py: solo HTTP y documentación
├── controllers/<dominio>/  servicio_*.py y controlador_*.py: lógica de negocio
├── dependencies/           Dependencias reutilizables (JWT y roles)
├── exceptions/             ExcepcionAplicacion y manejadores uniformes
├── utils/                  Utilidades transversales (fechas, logging, YouTube)
│   └── static/correos/     Plantillas HTML de los correos
├── migrations/             Alembic
├── infra/                  CORS de los buckets de R2
├── Dockerfile, render.yaml Imagen y blueprint para Render
└── tests/                  pytest
```

## Convenciones

- **Capas:** la ruta recibe la petición y delega; el servicio tiene la lógica; el modelo y el esquema describen los datos. Una ruta nunca consulta la base directamente.
- **Errores:** toda respuesta de error tiene la forma `{ "codigo", "mensaje", "detalles" }`. Los errores de negocio se lanzan como subclases de `ExcepcionAplicacion`. Si PostgreSQL no responde, la API devuelve 503 `BASE_DATOS_NO_DISPONIBLE`.
- **Swagger:** cada ruta declara `summary`, `description`, `operation_id`, `response_model` y sus errores con `respuestas_error(...)`.
- **Versionado:** todas las rutas cuelgan de `/v1`.
- **Nombres en español** para módulos, funciones y campos.
