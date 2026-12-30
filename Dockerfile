# Imagen del backend para Render (o cualquier servicio de contenedores).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000

WORKDIR /app

# Primero las dependencias: si solo cambia el código, Docker reutiliza esta capa.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Sin privilegios de root. Las carpetas media/ y privado/ solo se usan con ALMACENAMIENTO=local.
RUN useradd --create-home --uid 10001 novaclass \
    && mkdir -p media privado \
    && chown -R novaclass:novaclass /app
USER novaclass

EXPOSE 8000

# Render define $PORT. --proxy-headers hace que FastAPI vea el esquema https y la IP real
# que llegan en X-Forwarded-*. Las migraciones van en el preDeployCommand de render.yaml.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --workers ${WEB_CONCURRENCY:-2}"]
