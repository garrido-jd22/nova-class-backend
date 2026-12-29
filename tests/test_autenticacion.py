"""Pruebas de registro, inicio, renovación y cierre de sesión."""

from controllers.autenticacion.servicio_cookies import COOKIE_ACCESO, COOKIE_REFRESCO


def datos_registro(correo="laura@correo.com", contrasena="Clave123!"):
    return {"nombres": "Laura", "apellidos": "Gómez", "correo": correo, "contrasena": contrasena}


def test_registro_pide_codigo_y_luego_crea_la_cuenta(cliente, correos):
    inicio = cliente.post("/v1/autenticacion/registro", json=datos_registro("Laura@Correo.com"))
    assert inicio.status_code == 202
    assert inicio.json()["correo"] == "la***@correo.com"
    assert correos[-1].destinatario == "laura@correo.com"
    # Todavía no existe la cuenta: no puede iniciar sesión.
    assert cliente.post("/v1/autenticacion/iniciar-sesion", json={"correo": "laura@correo.com", "contrasena": "Clave123!"}).status_code == 401

    import re

    codigo = re.search(r"Código: (\d{5})", correos[-1].texto).group(1)
    id_registro = inicio.json()["id_registro"]
    incorrecto = "00000" if codigo != "00000" else "11111"
    error = cliente.post("/v1/autenticacion/registro/confirmar", json={"id_registro": id_registro, "codigo": incorrecto})
    assert error.status_code == 400 and error.json()["codigo"] == "CODIGO_OTP_INVALIDO"

    respuesta = cliente.post("/v1/autenticacion/registro/confirmar", json={"id_registro": id_registro, "codigo": codigo})
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["usuario"]["rol"] == "estudiante"
    assert cuerpo["usuario"]["correo"] == "laura@correo.com"
    assert "contrasena_hash" not in cuerpo["usuario"]
    assert COOKIE_ACCESO in respuesta.cookies and COOKIE_REFRESCO in respuesta.cookies
    assert cliente.get("/v1/cuenta/yo").json()["correo"] == "laura@correo.com"


def test_registro_rechaza_correo_repetido(cliente, registrar):
    assert registrar(datos_registro()).status_code == 201
    respuesta = cliente.post("/v1/autenticacion/registro", json=datos_registro())
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "CORREO_YA_REGISTRADO"


def test_registro_rechaza_contrasena_debil(cliente):
    for debil in ("corta", "clave123!", "CLAVE123!", "Clavesegura!", "Clave1234"):
        respuesta = cliente.post("/v1/autenticacion/registro", json=datos_registro(contrasena=debil))
        assert respuesta.status_code == 422, debil
        assert respuesta.json()["detalles"][0]["campo"] == "contrasena"


def test_inicio_sesion_con_credenciales_invalidas(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("ana@correo.com")
    assert iniciar_sesion("ana@correo.com", "Incorrecta1").json()["codigo"] == "CREDENCIALES_INVALIDAS"
    assert iniciar_sesion("noexiste@correo.com").status_code == 401


def test_usuario_inactivo_no_inicia_sesion(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("inactivo@correo.com", activo=False)
    respuesta = iniciar_sesion("inactivo@correo.com")
    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "USUARIO_INACTIVO"


def test_token_bearer_funciona_para_swagger(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("ana@correo.com")
    token = iniciar_sesion("ana@correo.com").json()["token_acceso"]
    cliente.cookies.clear()
    respuesta = cliente.get("/v1/cuenta/yo", headers={"Authorization": f"Bearer {token}"})
    assert respuesta.status_code == 200


def test_renovar_rota_el_token_de_refresco(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("ana@correo.com")
    iniciar_sesion("ana@correo.com")
    refresco_original = cliente.cookies.get(COOKIE_REFRESCO)

    assert cliente.post("/v1/autenticacion/renovar").status_code == 200
    assert cliente.cookies.get(COOKIE_REFRESCO) != refresco_original

    # El token usado ya no sirve.
    cliente.cookies.clear()
    cliente.cookies.set(COOKIE_REFRESCO, refresco_original)
    assert cliente.post("/v1/autenticacion/renovar").json()["codigo"] == "SESION_INVALIDA"


def test_cerrar_sesion_revoca_y_borra_cookies(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("ana@correo.com")
    iniciar_sesion("ana@correo.com")
    refresco = cliente.cookies.get(COOKIE_REFRESCO)

    assert cliente.post("/v1/autenticacion/cerrar-sesion").status_code == 204
    assert cliente.get("/v1/cuenta/yo").status_code == 401

    cliente.cookies.clear()
    cliente.cookies.set(COOKIE_REFRESCO, refresco)
    assert cliente.post("/v1/autenticacion/renovar").status_code == 401


def test_sin_sesion_responde_no_autenticado(cliente):
    respuesta = cliente.get("/v1/cuenta/yo")
    assert respuesta.status_code == 401
    assert respuesta.json()["codigo"] == "NO_AUTENTICADO"
