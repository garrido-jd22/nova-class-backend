"""Pruebas de la solicitud de rol docente."""

from models.autenticacion.usuario import RolUsuario

MOTIVO = "Soy docente de primaria y quiero publicar un curso sobre inclusión."


def test_estudiante_solicita_y_admin_aprueba(cliente, crear_usuario, iniciar_sesion, correos):
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    crear_usuario("ana@correo.com")

    iniciar_sesion("ana@correo.com")
    assert cliente.get("/v1/cuenta/solicitud-docente").json() is None
    creada = cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": MOTIVO})
    assert creada.status_code == 201
    assert creada.json()["estado"] == "pendiente"
    assert [c.destinatario for c in correos] == ["admin@correo.com"]

    repetida = cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": MOTIVO})
    assert repetida.status_code == 409

    cliente.cookies.clear()
    iniciar_sesion("admin@correo.com")
    pendientes = cliente.get("/v1/solicitudes-docente", params={"estado": "pendiente"}).json()
    assert pendientes["total"] == 1
    assert pendientes["elementos"][0]["usuario"]["correo"] == "ana@correo.com"

    solicitud_id = pendientes["elementos"][0]["id"]
    aprobada = cliente.post(f"/v1/solicitudes-docente/{solicitud_id}/aprobar", json={"respuesta": "¡Bienvenida!"})
    assert aprobada.status_code == 200
    assert aprobada.json()["estado"] == "aprobada"
    assert correos[-1].destinatario == "ana@correo.com"
    assert "¡Bienvenida!" in correos[-1].texto

    assert cliente.post(f"/v1/solicitudes-docente/{solicitud_id}/rechazar").status_code == 409

    cliente.cookies.clear()
    iniciar_sesion("ana@correo.com")
    assert cliente.get("/v1/cuenta/yo").json()["rol"] == "docente"
    assert cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": MOTIVO}).status_code == 409


def test_admin_rechaza_y_estudiante_puede_volver_a_pedir(cliente, crear_usuario, iniciar_sesion, correos):
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    crear_usuario("ana@correo.com")
    iniciar_sesion("ana@correo.com")
    solicitud_id = cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": MOTIVO}).json()["id"]

    cliente.cookies.clear()
    iniciar_sesion("admin@correo.com")
    rechazada = cliente.post(f"/v1/solicitudes-docente/{solicitud_id}/rechazar")
    assert rechazada.json()["estado"] == "rechazada"

    cliente.cookies.clear()
    iniciar_sesion("ana@correo.com")
    assert cliente.get("/v1/cuenta/yo").json()["rol"] == "estudiante"
    assert cliente.get("/v1/cuenta/solicitud-docente").json()["estado"] == "rechazada"
    assert cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": MOTIVO}).status_code == 201


def test_motivo_corto_y_estudiante_no_ve_solicitudes(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("ana@correo.com")
    iniciar_sesion("ana@correo.com")
    assert cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": "corto"}).status_code == 422
    assert cliente.get("/v1/solicitudes-docente").status_code == 403
