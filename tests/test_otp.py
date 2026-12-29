"""Bloqueo por intentos fallidos y desbloqueo con el código enviado al correo."""

import re

from controllers.autenticacion import servicio_otp
from tests.conftest import CONTRASENA_PRUEBA

LOGIN = "/v1/autenticacion/iniciar-sesion"


def _codigo(correos: list) -> str:
    return re.search(r"Código: (\d{5})", correos[-1].texto).group(1)


def _bloquear(cliente, correo: str) -> dict:
    for _ in range(servicio_otp.MAXIMO_INTENTOS_LOGIN - 1):
        respuesta = cliente.post(LOGIN, json={"correo": correo, "contrasena": "Incorrecta1"})
        assert respuesta.status_code == 401
    respuesta = cliente.post(LOGIN, json={"correo": correo, "contrasena": "Incorrecta1"})
    assert respuesta.status_code == 202, respuesta.text
    return respuesta.json()


def test_bloqueo_y_desbloqueo_con_codigo(cliente, crear_usuario, correos):
    crear_usuario("ana@correo.com")
    desafio = _bloquear(cliente, "ana@correo.com")
    assert desafio["requiere_otp"] is True
    assert desafio["correo"] == "an***@correo.com"
    assert len(correos) == 1 and correos[0].destinatario == "ana@correo.com"
    codigo = _codigo(correos)

    # Bloqueada: ni la contraseña correcta inicia sesión, y no se reenvía otro correo.
    respuesta = cliente.post(LOGIN, json={"correo": "ana@correo.com", "contrasena": CONTRASENA_PRUEBA})
    assert respuesta.status_code == 202 and respuesta.json()["id_desafio"] == desafio["id_desafio"]
    assert len(correos) == 1

    incorrecto = "00000" if codigo != "00000" else "11111"
    error = cliente.post("/v1/autenticacion/otp/verificar", json={"id_desafio": desafio["id_desafio"], "codigo": incorrecto})
    assert error.status_code == 400
    assert error.json()["codigo"] == "CODIGO_OTP_INVALIDO" and error.json()["detalles"]["intentos_restantes"] == 4

    ok = cliente.post("/v1/autenticacion/otp/verificar", json={"id_desafio": desafio["id_desafio"], "codigo": codigo})
    assert ok.status_code == 200 and ok.json()["usuario"]["correo"] == "ana@correo.com"
    assert "nc_acceso" in ok.cookies or cliente.cookies.get("nc_acceso")
    assert cliente.get("/v1/cuenta/yo").status_code == 200

    # El código ya no sirve y el acceso normal vuelve a funcionar.
    repetido = cliente.post("/v1/autenticacion/otp/verificar", json={"id_desafio": desafio["id_desafio"], "codigo": codigo})
    assert repetido.json()["codigo"] == "DESAFIO_OTP_INVALIDO"
    assert cliente.post(LOGIN, json={"correo": "ana@correo.com", "contrasena": CONTRASENA_PRUEBA}).status_code == 200


def test_intentos_agotados_y_reenvio(cliente, crear_usuario, correos, monkeypatch):
    crear_usuario("beto@correo.com")
    desafio = _bloquear(cliente, "beto@correo.com")
    codigo = _codigo(correos)
    incorrecto = "00000" if codigo != "00000" else "11111"
    url = "/v1/autenticacion/otp/verificar"
    for _ in range(servicio_otp.MAXIMO_INTENTOS_OTP - 1):
        assert cliente.post(url, json={"id_desafio": desafio["id_desafio"], "codigo": incorrecto}).json()["codigo"] == "CODIGO_OTP_INVALIDO"
    agotado = cliente.post(url, json={"id_desafio": desafio["id_desafio"], "codigo": incorrecto})
    assert agotado.json()["codigo"] == "CODIGO_OTP_VENCIDO"
    # Ni el código correcto sirve después de agotar los intentos.
    assert cliente.post(url, json={"id_desafio": desafio["id_desafio"], "codigo": codigo}).json()["codigo"] == "CODIGO_OTP_VENCIDO"

    # Reenviar antes de 60 s no se permite.
    reenviar = "/v1/autenticacion/otp/reenviar"
    espera = cliente.post(reenviar, json={"id_desafio": desafio["id_desafio"]})
    assert espera.status_code == 429 and espera.json()["codigo"] == "DEMASIADAS_SOLICITUDES"

    monkeypatch.setattr(servicio_otp, "SEGUNDOS_ENTRE_REENVIOS", 0)
    assert cliente.post(reenviar, json={"id_desafio": desafio["id_desafio"]}).status_code == 202
    nuevo = _codigo(correos)
    assert len(correos) == 2
    assert cliente.post(url, json={"id_desafio": desafio["id_desafio"], "codigo": nuevo}).status_code == 200

    # Máximo 3 envíos por hora.
    crear_usuario("caro@correo.com")
    cliente.post("/v1/autenticacion/cerrar-sesion")
    otro = _bloquear(cliente, "caro@correo.com")
    assert cliente.post(reenviar, json={"id_desafio": otro["id_desafio"]}).status_code == 202
    assert cliente.post(reenviar, json={"id_desafio": otro["id_desafio"]}).status_code == 202
    limite = cliente.post(reenviar, json={"id_desafio": otro["id_desafio"]})
    assert limite.status_code == 429


def test_restablecer_contrasena_desbloquea(cliente, crear_usuario, correos, monkeypatch):
    crear_usuario("dani@correo.com")
    desafio = _bloquear(cliente, "dani@correo.com")
    cliente.post("/v1/autenticacion/recuperar-contrasena", json={"correo": "dani@correo.com"})
    token = re.search(r"token=([\w-]+)", correos[-1].texto).group(1)
    assert cliente.post(
        "/v1/autenticacion/restablecer-contrasena", json={"token": token, "contrasena": "NuevaClave99!"}
    ).status_code == 200
    assert cliente.post(LOGIN, json={"correo": "dani@correo.com", "contrasena": "NuevaClave99!"}).status_code == 200
    verificar = cliente.post("/v1/autenticacion/otp/verificar", json={"id_desafio": desafio["id_desafio"], "codigo": "12345"})
    assert verificar.json()["codigo"] == "DESAFIO_OTP_INVALIDO"


def test_correo_inexistente_no_bloquea_ni_revela(cliente):
    for _ in range(6):
        assert cliente.post(LOGIN, json={"correo": "nadie@correo.com", "contrasena": "Incorrecta1"}).status_code == 401
