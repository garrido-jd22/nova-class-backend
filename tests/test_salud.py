"""Pruebas del endpoint de salud y del formato uniforme de errores."""

from sqlalchemy.exc import OperationalError

from database.database import get_db
from main import app


def test_salud_responde_ok(cliente):
    respuesta = cliente.get("/v1/salud")
    assert respuesta.status_code == 200
    assert respuesta.json()["base_datos"] == "ok"


def test_salud_sin_base_datos_responde_503(cliente):
    class SesionCaida:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("conexión rechazada"))

    app.dependency_overrides[get_db] = lambda: SesionCaida()
    respuesta = cliente.get("/v1/salud")
    assert respuesta.status_code == 503
    assert respuesta.json()["codigo"] == "BASE_DATOS_NO_DISPONIBLE"


def test_ruta_inexistente_usa_formato_de_error(cliente):
    respuesta = cliente.get("/v1/no-existe")
    assert respuesta.status_code == 404
    assert set(respuesta.json()) == {"codigo", "mensaje", "detalles"}


def test_swagger_disponible(cliente):
    assert cliente.get("/docs").status_code == 200
    assert "/v1/salud" in cliente.get("/openapi.json").json()["paths"]
