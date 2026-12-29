"""Pruebas de aprobación del curso y certificados."""

from models.autenticacion.usuario import RolUsuario


def _curso(cliente, iniciar_sesion, crear_usuario) -> tuple[str, list[str]]:
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Neuroeducación"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    for titulo, minutos in (("Lección 1", 50), ("Lección 2", 40)):
        cliente.post(
            f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": titulo, "duracion_minutos": minutos}
        )
    detalle = cliente.post(f"/v1/cursos/{curso_id}/publicar").json()
    cliente.post("/v1/autenticacion/cerrar-sesion")
    return curso_id, [leccion["id"] for leccion in detalle["modulos"][0]["lecciones"]]


def test_certificado_al_completar(cliente, crear_usuario, iniciar_sesion, correos):
    curso_id, lecciones = _curso(cliente, iniciar_sesion, crear_usuario)
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    url = f"/v1/aprendizaje/cursos/{curso_id}/certificado"

    assert cliente.post(url).json()["codigo"] == "NO_INSCRITO"
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{lecciones[0]}/completada")
    assert cliente.post(url).json()["codigo"] == "CURSO_SIN_TERMINAR"

    aula = cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{lecciones[1]}/completada").json()
    assert aula["progreso"]["completado"] is True
    assert aula["certificado_codigo"] is None

    respuesta = cliente.post(url)
    assert respuesta.status_code == 201
    certificado = respuesta.json()
    assert certificado["codigo"].startswith("NC-") and len(certificado["codigo"]) == 12
    assert certificado["nombre_estudiante"] == "Prueba Usuario"
    assert certificado["titulo_curso"] == "Neuroeducación"
    assert certificado["horas"] == 2  # 90 minutos
    assert len(correos) == 1 and certificado["codigo"] in correos[0].texto

    # Pedirlo otra vez devuelve el mismo, sin otro correo.
    otra = cliente.post(url)
    assert otra.status_code == 200 and otra.json()["codigo"] == certificado["codigo"]
    assert len(correos) == 1

    assert cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()["certificado_codigo"] == certificado["codigo"]
    assert cliente.get("/v1/aprendizaje").json()[0]["certificado_codigo"] == certificado["codigo"]
    assert [c["codigo"] for c in cliente.get("/v1/aprendizaje/certificados").json()] == [certificado["codigo"]]

    # Verificación pública, sin sesión y sin importar mayúsculas.
    cliente.post("/v1/autenticacion/cerrar-sesion")
    verificado = cliente.get(f"/v1/certificados/{certificado['codigo'].lower()}")
    assert verificado.status_code == 200
    assert verificado.json()["nombre_estudiante"] == "Prueba Usuario"
    assert cliente.get("/v1/certificados/NC-XXXX-XXXX").status_code == 404


def test_certificado_se_conserva_si_se_borra_el_curso(cliente, crear_usuario, iniciar_sesion):
    curso_id, lecciones = _curso(cliente, iniciar_sesion, crear_usuario)
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    for leccion in lecciones:
        cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{leccion}/completada")
    codigo = cliente.post(f"/v1/aprendizaje/cursos/{curso_id}/certificado").json()["codigo"]
    cliente.post("/v1/autenticacion/cerrar-sesion")

    iniciar_sesion("laura@correo.com")
    assert cliente.delete(f"/v1/cursos/{curso_id}").status_code == 204
    verificado = cliente.get(f"/v1/certificados/{codigo}").json()
    assert verificado["titulo_curso"] == "Neuroeducación"
