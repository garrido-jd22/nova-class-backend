"""Pruebas de recuperación de contraseña."""

import re

from models.autenticacion.token_recuperacion import TokenRecuperacion


def _token_del_correo(mensaje) -> str:
    return re.search(r"token=([\w-]+)", mensaje.texto).group(1)


def test_misma_respuesta_si_el_correo_no_existe(cliente, correos):
    respuesta = cliente.post("/v1/autenticacion/recuperar-contrasena", json={"correo": "nadie@correo.com"})
    assert respuesta.status_code == 202
    assert correos == []


def test_flujo_completo_de_recuperacion(cliente, crear_usuario, iniciar_sesion, correos, sesion_prueba):
    crear_usuario("ana@correo.com")
    assert iniciar_sesion("ana@correo.com").status_code == 200

    respuesta = cliente.post("/v1/autenticacion/recuperar-contrasena", json={"correo": "ANA@correo.com"})
    assert respuesta.status_code == 202
    assert len(correos) == 1 and correos[0].destinatario == "ana@correo.com"
    token = _token_del_correo(correos[0])
    assert "/restablecer-contrasena?token=" in correos[0].html

    with sesion_prueba() as sesion:
        assert sesion.query(TokenRecuperacion).one().hash_token != token  # solo se guarda el hash

    respuesta = cliente.post(
        "/v1/autenticacion/restablecer-contrasena", json={"token": token, "contrasena": "NuevaClave99!"}
    )
    assert respuesta.status_code == 200
    assert correos[-1].asunto.startswith("Tu contraseña")

    # Las sesiones abiertas se revocaron (no se pueden renovar) y la contraseña nueva funciona.
    cliente.cookies.clear()
    assert cliente.post("/v1/autenticacion/renovar").status_code == 401
    assert iniciar_sesion("ana@correo.com").status_code == 401
    assert iniciar_sesion("ana@correo.com", "NuevaClave99!").status_code == 200

    # El enlace es de un solo uso.
    reutilizado = cliente.post(
        "/v1/autenticacion/restablecer-contrasena", json={"token": token, "contrasena": "OtraClave99!"}
    )
    assert reutilizado.status_code == 400
    assert reutilizado.json()["codigo"] == "TOKEN_RECUPERACION_INVALIDO"


def test_no_envia_dos_correos_seguidos(cliente, crear_usuario, correos):
    crear_usuario("ana@correo.com")
    cliente.post("/v1/autenticacion/recuperar-contrasena", json={"correo": "ana@correo.com"})
    cliente.post("/v1/autenticacion/recuperar-contrasena", json={"correo": "ana@correo.com"})
    assert len(correos) == 1


def test_token_invalido(cliente):
    respuesta = cliente.post(
        "/v1/autenticacion/restablecer-contrasena", json={"token": "x" * 40, "contrasena": "NuevaClave99!"}
    )
    assert respuesta.status_code == 400
