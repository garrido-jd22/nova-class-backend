"""Inicio de sesión y registro con Google. La verificación con Google se simula."""

import pytest

from config import obtener_configuracion
from controllers.autenticacion import servicio_google
from models.autenticacion.usuario import RolUsuario, Usuario

CLIENT_ID = "123-abc.apps.googleusercontent.com"


def _token(sub="g-1", correo="lucia@gmail.com", verificado=True, **extra):
    return {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": sub,
        "email": correo,
        "email_verified": verificado,
        "given_name": "Lucía",
        "family_name": "Pérez",
        **extra,
    }


@pytest.fixture
def google(monkeypatch):
    """Configura el Client ID y deja elegir qué devuelve la verificación de Google."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    obtener_configuracion.cache_clear()
    estado = {"datos": _token(), "recibido": None}

    def verificar(credencial, client_id):
        estado["recibido"] = (credencial, client_id)
        if isinstance(estado["datos"], Exception):
            raise estado["datos"]
        return estado["datos"]

    monkeypatch.setattr(servicio_google, "verificar_credencial", verificar)
    yield estado
    obtener_configuracion.cache_clear()


CREDENCIAL = "eyJhbGciOiJSUzI1NiJ9.credencial-de-prueba"


def test_crea_la_cuenta_y_abre_sesion(cliente, google, sesion_prueba):
    respuesta = cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL})
    assert respuesta.status_code == 200, respuesta.text
    usuario = respuesta.json()["usuario"]
    assert usuario["correo"] == "lucia@gmail.com" and usuario["rol"] == "estudiante"
    assert usuario["nombres"] == "Lucía" and usuario["apellidos"] == "Pérez"
    assert google["recibido"] == (CREDENCIAL, CLIENT_ID)
    assert "nc_acceso" in respuesta.cookies and "nc_refresco" in respuesta.cookies
    assert cliente.get("/v1/cuenta/yo").json()["correo"] == "lucia@gmail.com"
    with sesion_prueba() as sesion:
        assert sesion.query(Usuario).filter_by(correo="lucia@gmail.com").one().google_sub == "g-1"


def test_registro_como_padre(cliente, google):
    respuesta = cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL, "tipo_cuenta": "padre"})
    assert respuesta.json()["usuario"]["rol"] == "padre"


def test_vincula_una_cuenta_existente_y_conserva_su_rol(cliente, google, crear_usuario, sesion_prueba):
    crear_usuario("lucia@gmail.com", RolUsuario.DOCENTE)
    with sesion_prueba() as sesion:
        usuario = sesion.query(Usuario).filter_by(correo="lucia@gmail.com").one()
        usuario.intentos_fallidos = 5
        from utils.fechas import ahora_utc

        usuario.bloqueado_en = ahora_utc()
        sesion.commit()
    respuesta = cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL, "tipo_cuenta": "padre"})
    assert respuesta.status_code == 200
    assert respuesta.json()["usuario"]["rol"] == "docente"
    with sesion_prueba() as sesion:
        usuario = sesion.query(Usuario).filter_by(correo="lucia@gmail.com").one()
        assert usuario.google_sub == "g-1" and usuario.bloqueado_en is None and usuario.intentos_fallidos == 0
    # Sigue pudiendo entrar con su contraseña.
    assert cliente.post(
        "/v1/autenticacion/iniciar-sesion", json={"correo": "lucia@gmail.com", "contrasena": "Clave123!"}
    ).status_code == 200


def test_reconoce_la_cuenta_por_google_aunque_cambie_el_correo(cliente, google):
    cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL})
    google["datos"] = _token(correo="lucia.nuevo@gmail.com")
    respuesta = cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL})
    assert respuesta.json()["usuario"]["correo"] == "lucia@gmail.com"


def test_rechaza_tokens_invalidos_o_correos_sin_verificar(cliente, google):
    google["datos"] = ValueError("Token expired")
    assert cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL}).json()["codigo"] == "GOOGLE_INVALIDO"
    google["datos"] = _token(verificado=False)
    assert cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL}).status_code == 401
    google["datos"] = _token(iss="https://otro-emisor.com")
    assert cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL}).status_code == 401


def test_cuenta_desactivada(cliente, google, crear_usuario):
    crear_usuario("lucia@gmail.com", activo=False)
    assert cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL}).json()["codigo"] == "USUARIO_INACTIVO"


def test_sin_client_id_no_esta_disponible(cliente, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    obtener_configuracion.cache_clear()
    try:
        respuesta = cliente.post("/v1/autenticacion/google", json={"credencial": CREDENCIAL})
        assert respuesta.status_code == 503 and respuesta.json()["codigo"] == "GOOGLE_NO_CONFIGURADO"
    finally:
        obtener_configuracion.cache_clear()
