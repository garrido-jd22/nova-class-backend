"""Pruebas de la gestión de usuarios por el administrador."""

from models.autenticacion.usuario import RolUsuario


def test_estudiante_no_puede_listar_usuarios(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    respuesta = cliente.get("/v1/usuarios")
    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "PERMISO_DENEGADO"


def test_admin_lista_filtra_y_cambia_rol(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    estudiante = crear_usuario("ana@correo.com")
    iniciar_sesion("admin@correo.com")

    lista = cliente.get("/v1/usuarios", params={"busqueda": "ana"}).json()
    assert lista["total"] == 1

    respuesta = cliente.patch(f"/v1/usuarios/{estudiante.id}", json={"rol": "docente"})
    assert respuesta.status_code == 200
    assert respuesta.json()["rol"] == "docente"
    assert cliente.get("/v1/usuarios", params={"rol": "docente"}).json()["total"] == 1


def test_admin_crea_docente(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    iniciar_sesion("admin@correo.com")
    respuesta = cliente.post(
        "/v1/usuarios",
        json={"correo": "doc@correo.com", "nombres": "Doc", "contrasena": "Clave123!", "rol": "docente"},
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["rol"] == "docente"


def test_admin_no_puede_desactivarse_ni_quitarse_el_rol(cliente, crear_usuario, iniciar_sesion):
    admin = crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    iniciar_sesion("admin@correo.com")
    assert cliente.patch(f"/v1/usuarios/{admin.id}", json={"activo": False}).status_code == 409
    assert cliente.patch(f"/v1/usuarios/{admin.id}", json={"rol": "docente"}).status_code == 409


def test_usuario_desactivado_pierde_acceso(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    ana = crear_usuario("ana@correo.com")
    iniciar_sesion("admin@correo.com")
    cliente.patch(f"/v1/usuarios/{ana.id}", json={"activo": False})

    cliente.cookies.clear()
    assert iniciar_sesion("ana@correo.com").status_code == 403


def test_usuario_inexistente_responde_404(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    iniciar_sesion("admin@correo.com")
    respuesta = cliente.get("/v1/usuarios/00000000-0000-0000-0000-000000000000")
    assert respuesta.status_code == 404
