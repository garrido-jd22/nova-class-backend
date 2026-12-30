"""Conexión a PostgreSQL, sesión por solicitud y clase base de los modelos."""

from collections.abc import Generator

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import obtener_configuracion

configuracion = obtener_configuracion()

# Nombres de restricciones estables: Alembic genera migraciones predecibles.
CONVENCION_NOMBRES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Clase base de todos los modelos SQLAlchemy."""

    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)


# pool_pre_ping y pool_recycle: Neon suspende la base cuando no hay uso y corta las conexiones
# inactivas; así la aplicación descarta las muertas en vez de fallar en la siguiente petición.
engine = create_engine(
    configuracion.url_base_datos,
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=configuracion.postgres_tamano_pool,
    max_overflow=configuracion.postgres_desborde_pool,
    connect_args={"connect_timeout": configuracion.postgres_tiempo_conexion},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Entrega una sesión de base de datos por solicitud y garantiza su cierre."""
    sesion = SessionLocal()
    try:
        yield sesion
    finally:
        sesion.close()
