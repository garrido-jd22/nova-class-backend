"""Fixtures comunes: API sobre una base SQLite en memoria, sin necesidad de PostgreSQL."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import main
import models  # noqa: F401  Registra todas las tablas antes de create_all
from controllers.autenticacion.servicio_contrasena import generar_hash
from database.database import Base, get_db
from models.autenticacion.usuario import RolUsuario, Usuario

CONTRASENA_PRUEBA = "Clave123!"


@pytest.fixture
def sesion_prueba() -> Generator[sessionmaker, None, None]:
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
    yield fabrica
    motor.dispose()


@pytest.fixture
def cliente(sesion_prueba, monkeypatch) -> Generator[TestClient, None, None]:
    def obtener_sesion_prueba() -> Generator[Session, None, None]:
        with sesion_prueba() as sesion:
            yield sesion

    # El arranque (administrador inicial) y las rutas usan la base de pruebas.
    monkeypatch.setattr(main, "SessionLocal", sesion_prueba)
    main.app.dependency_overrides[get_db] = obtener_sesion_prueba
    with TestClient(main.app) as cliente_http:
        yield cliente_http
    main.app.dependency_overrides.clear()


@pytest.fixture
def crear_usuario(sesion_prueba):
    """Crea un usuario directamente en la base de pruebas."""

    def _crear(correo: str, rol: RolUsuario = RolUsuario.ESTUDIANTE, activo: bool = True) -> Usuario:
        with sesion_prueba() as sesion:
            usuario = Usuario(
                correo=correo,
                nombres="Prueba",
                apellidos="Usuario",
                contrasena_hash=generar_hash(CONTRASENA_PRUEBA),
                rol=rol,
                activo=activo,
            )
            sesion.add(usuario)
            sesion.commit()
            return usuario

    return _crear


@pytest.fixture
def iniciar_sesion(cliente):
    """Inicia sesión y deja las cookies en el cliente."""

    def _iniciar(correo: str, contrasena: str = CONTRASENA_PRUEBA):
        return cliente.post("/v1/autenticacion/iniciar-sesion", json={"correo": correo, "contrasena": contrasena})

    return _iniciar


@pytest.fixture
def correos(monkeypatch) -> list:
    """Captura los correos que las rutas programan en segundo plano, sin SMTP."""
    from routes.aprendizaje import rutas_aprendizaje
    from routes.autenticacion import rutas_autenticacion
    from routes.cursos import rutas_cursos
    from routes.solicitudes import rutas_solicitudes_docente
    from routes.usuarios import rutas_cuenta

    enviados: list = []

    async def capturar(mensaje) -> bool:
        enviados.append(mensaje)
        return True

    for modulo in (rutas_aprendizaje, rutas_autenticacion, rutas_cursos, rutas_solicitudes_docente, rutas_cuenta):
        monkeypatch.setattr(modulo, "enviar_correo", capturar)
    return enviados


@pytest.fixture
def registrar(cliente, correos):
    """Registro completo en dos pasos: datos y luego el código que llegó al correo."""
    import re

    def _registrar(datos: dict):
        inicio = cliente.post("/v1/autenticacion/registro", json=datos)
        assert inicio.status_code == 202, inicio.text
        codigo = re.search(r"Código: (\d{5})", correos[-1].texto).group(1)
        return cliente.post(
            "/v1/autenticacion/registro/confirmar",
            json={"id_registro": inicio.json()["id_registro"], "codigo": codigo},
        )

    return _registrar
