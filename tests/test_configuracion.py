"""Apariencia de la plataforma."""

from models.autenticacion.usuario import RolUsuario


def test_color_por_defecto_y_edicion(cliente, crear_usuario, iniciar_sesion):
    assert cliente.get("/v1/configuracion").json()["color"] == "azul"

    nueva = {"color": "esmeralda"}
    assert cliente.put("/v1/configuracion", json=nueva).status_code == 401

    crear_usuario("profe@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("profe@correo.com")
    assert cliente.put("/v1/configuracion", json=nueva).status_code == 403
    cliente.post("/v1/autenticacion/cerrar-sesion")

    crear_usuario("admin2@correo.com", RolUsuario.ADMINISTRADOR)
    iniciar_sesion("admin2@correo.com")
    assert cliente.put("/v1/configuracion", json={"color": "rojo"}).status_code == 422
    assert cliente.put("/v1/configuracion", json=nueva).json()["color"] == "esmeralda"

    # Es pública y queda guardada.
    cliente.post("/v1/autenticacion/cerrar-sesion")
    assert cliente.get("/v1/configuracion").json()["color"] == "esmeralda"
