# Despliegue de NovaClass

| Pieza | Servicio | Plan |
|---|---|---|
| Frontend (Next.js) | Vercel | Hobby |
| Backend (FastAPI en Docker) | Render | Starter |
| Base de datos (PostgreSQL) | Neon | Free |
| Archivos (fotos, portadas, PDF, videos, entregas) | Cloudflare R2 | Pago por uso, con capa gratuita |

```text
Navegador ──► Vercel (novaclass.vercel.app)
                │  /api/* se reenvía a Render (mismo dominio: las cookies funcionan)
                ▼
             Render (FastAPI) ──► Neon (PostgreSQL)
                │  firma URLs temporales
                ▼
Navegador ◄──► Cloudflare R2  (sube y ve PDF y videos directo, sin pasar por Render)
```

Orden recomendado: **Neon → R2 → Render → Vercel → volver a Render** para poner la URL final de Vercel.

Ninguna clave va en el repositorio: todas se cargan en el panel de cada servicio.

---

## 1. Neon (base de datos)

1. Crea un proyecto en Neon (elige la región más cercana a la de Render; `render.yaml` usa `oregon`, o sea US West).
2. Crea la base `novaclass`.
3. En **Connect**, activa **Connection pooling** y copia la cadena. Se ve así:
   `postgresql://usuario:clave@ep-xxxx-pooler.us-west-2.aws.neon.tech/novaclass?sslmode=require`
4. Guárdala: será `DATABASE_URL` en Render. El backend la convierte sola al driver `psycopg` y descarta conexiones dormidas (Neon suspende la base cuando no hay uso).

> Las migraciones (`alembic upgrade head`) las corre Render antes de cada despliegue. No hace falta correrlas a mano.

## 2. Cloudflare R2 (archivos)

1. En Cloudflare, abre **R2** y crea dos buckets:
   - `novaclass-publico`: fotos de perfil y portadas.
   - `novaclass-privado`: materiales PDF, videos y entregas. **Nunca** lo hagas público.
2. En `novaclass-publico`, en **Settings → Public access**, conecta un dominio propio (por ejemplo `media.tudominio.com`) o activa el subdominio `r2.dev`. Esa URL será `R2_URL_PUBLICA`. El subdominio `r2.dev` tiene límites de uso; para producción conviene el dominio propio.
3. Configura CORS en cada bucket (**Settings → CORS policy**) con los archivos de este repositorio, cambiando `https://TU-PROYECTO.vercel.app` por tu dominio real:
   - `infra/r2-cors-privado.json` en el bucket privado. Permite `PUT` (subidas directas desde el navegador) y `GET` con `Range` (video y visor PDF).
   - `infra/r2-cors-publico.json` en el bucket público.
4. En **R2 → Manage API tokens**, crea un token con permiso **Object Read & Write** solo para esos dos buckets. Copia:
   - Access Key ID → `R2_ACCESS_KEY_ID`
   - Secret Access Key → `R2_SECRET_ACCESS_KEY` (solo se muestra una vez)
   - El Account ID (aparece en la página de R2) → `R2_ACCOUNT_ID`

## 3. Render (backend)

1. Sube el backend a GitHub (el repositorio debe tener `Dockerfile` y `render.yaml` en la raíz).
2. En Render: **New → Blueprint**, elige el repositorio. Render lee `render.yaml` y crea el servicio `novaclass-api` (Docker, plan Starter, health check en `/v1/salud`, migraciones en el *pre-deploy*).
3. Completa las variables que pide (las marcadas `sync: false`):

| Variable | Valor |
|---|---|
| `DATABASE_URL` | La cadena *pooled* de Neon |
| `URL_FRONTEND` | `https://TU-PROYECTO.vercel.app` (por ahora puedes poner un valor temporal) |
| `CORS_ORIGENES` | Igual que `URL_FRONTEND` |
| `URL_BACKEND` | `https://novaclass-api.onrender.com` (la URL que te da Render) |
| `ADMIN_CORREO`, `ADMIN_CONTRASENA` | El administrador inicial. Usa una contraseña fuerte |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | Del paso 2 |
| `R2_URL_PUBLICA` | El dominio público del bucket público |
| `GOOGLE_CLIENT_ID` | El ID de cliente de Google (ver *Inicio de sesión con Google*) |
| `SMTP_SERVER`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | Tu cuenta de correo. Si usas Gmail, una *contraseña de aplicación* nueva |

`JWT_SECRETO` se genera solo. `ENTORNO=produccion` oculta Swagger y `COOKIE_SEGURA=True` exige HTTPS. `ALMACENAMIENTO=r2` y los nombres de los buckets ya vienen puestos.

4. Despliega. Revisa `https://novaclass-api.onrender.com/v1/salud`: debe responder `"estado":"ok"` y `"base_datos":"ok"`. Si faltan variables de R2, el servicio no arranca y el log dice cuáles faltan.

## 4. Vercel (frontend)

1. Sube el frontend a GitHub e impórtalo en Vercel (**Add New → Project**). Detecta Next.js solo.
2. En **Settings → Environment Variables** (entorno *Production*):

| Variable | Valor |
|---|---|
| `NEXT_PUBLIC_API_URL` | `/api` |
| `BACKEND_URL` | `https://novaclass-api.onrender.com` |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | El ID de cliente de Google (opcional) |

3. Despliega. Con esto, el navegador llama a `https://TU-PROYECTO.vercel.app/api/v1/...` y Vercel lo reenvía a Render (`rewrites` en `next.config.ts`). Las cookies de sesión quedan en el dominio de Vercel, así que funcionan aunque Render esté en otro dominio. El servidor de Next (páginas y `proxy.ts`) llama directo a `BACKEND_URL`.

## Inicio de sesión con Google

1. En [Google Cloud Console](https://console.cloud.google.com/), crea un proyecto (o usa uno existente).
2. **APIs y servicios → Pantalla de consentimiento de OAuth** (en la consola nueva: *Google Auth Platform → Branding*): tipo **Externo**, nombre "NovaClass", tu correo de soporte y el dominio de Vercel. Publica la app para que cualquier cuenta de Google pueda entrar.
3. **Credenciales → Crear credenciales → ID de cliente de OAuth → Aplicación web**. En **Orígenes autorizados de JavaScript** agrega:
   - `https://nova-class-frontend.vercel.app`
   - `http://localhost:3000` y `http://localhost` (para desarrollar)

   No hace falta ninguna URI de redirección: el botón usa ventana emergente.
4. Copia el **ID de cliente** (termina en `.apps.googleusercontent.com`). No es secreto. Ponlo en:
   - Render: `GOOGLE_CLIENT_ID`
   - Vercel: `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (y vuelve a desplegar, porque se incluye en el build)
5. No necesitas el "secreto de cliente": el backend solo verifica el token con las llaves públicas de Google.

Sin estas variables, el botón no aparece y el resto sigue funcionando igual.

## 5. Cerrar el círculo

1. Vuelve a Render y pon la URL real de Vercel en `URL_FRONTEND` y `CORS_ORIGENES`.
2. Pon esa misma URL en los dos archivos de CORS de R2.
3. Prueba: registro con código al correo, iniciar sesión, subir una foto de perfil, crear un curso, subir un PDF y un video a una lección, y verlos como estudiante.

## Dominio propio (opcional)

Si usas `novaclass.com` para el frontend y `api.novaclass.com` para Render, puedes dejar de usar el reenvío `/api`: pon `NEXT_PUBLIC_API_URL=https://api.novaclass.com`, `COOKIE_DOMINIO=.novaclass.com` en Render y agrega el dominio a `CORS_ORIGENES`. Mientras tanto, el reenvío `/api` es lo más simple.

## Cosas a tener en cuenta

- **Los archivos grandes no pasan por Vercel ni por Render.** PDF y videos de las lecciones se suben y se ven directo en R2 con URLs firmadas. Las fotos, portadas y entregas de exámenes sí pasan por `/api` (son pequeñas: 5 MB y 10 MB por archivo). Si alguna vez Vercel rechaza una subida por tamaño, la salida es el dominio propio de arriba o pasar esas subidas al mismo flujo de URL firmada.
- **URLs firmadas:** duran `MINUTOS_URL_FIRMADA` (60 por defecto). El reproductor pide una nueva sola si vence a mitad del video.
- **Límites:** `MEGAS_MAXIMOS_MATERIAL` (25) y `MEGAS_MAXIMOS_VIDEO` (500) en Render. Si los cambias, cambia también `LESSON_FILE_RULES` en `src/config/courses.ts` del frontend.
- **Neon Free** suspende la base tras unos minutos sin uso; la primera petición después tarda un poco más.
- **Copias de seguridad:** Neon guarda historial de cambios limitado en el plan Free. Antes de tener usuarios reales, programa un `pg_dump` periódico.
- **Variables locales:** en desarrollo todo sigue igual: `ALMACENAMIENTO=local`, Postgres en Docker y `NEXT_PUBLIC_API_URL=http://localhost:8000`.

## Probar la imagen de Docker en tu equipo

```powershell
docker build -t novaclass-api .
docker run --rm -p 8000:8000 --env-file .env -e PORT=8000 novaclass-api
```

Con Postgres en Docker en tu equipo, usa `POSTGRES_HOST=host.docker.internal` en ese `.env`.
