"""Los padres se registran con su propio rol y toman cursos como los estudiantes."""


def test_padre_toma_cursos_como_estudiante(cliente, crear_usuario, iniciar_sesion, registrar):
    from models.autenticacion.usuario import RolUsuario

    crear_usuario("profe@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("profe@correo.com")
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Crianza positiva", "audiencia": "estudiantes"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Lección 1"})
    cliente.post(f"/v1/cursos/{curso_id}/publicar")
    cliente.post("/v1/autenticacion/cerrar-sesion")

    registro = registrar(
        {"nombres": "Marta", "apellidos": "Ríos", "correo": "marta@correo.com", "contrasena": "Clave123!", "tipo_cuenta": "padre"},
    )
    assert registro.status_code == 201, registro.text
    assert cliente.get("/v1/cuenta/yo").json()["rol"] == "padre"

    catalogo = cliente.get("/v1/catalogo").json()
    assert [c["id"] for c in catalogo["elementos"]] == [curso_id]
    assert cliente.post(f"/v1/aprendizaje/cursos/{curso_id}").status_code == 201

    # También puede pedir ser docente, como un estudiante.
    solicitud = cliente.post(
        "/v1/cuenta/solicitud-docente",
        json={"motivo": "Soy orientadora escolar y quiero compartir un curso para familias."},
    )
    assert solicitud.status_code == 201, solicitud.text
