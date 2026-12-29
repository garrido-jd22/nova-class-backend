"""Pruebas de la conversación de las lecciones."""

from models.autenticacion.usuario import RolUsuario


def _curso(cliente, iniciar_sesion, crear_usuario) -> tuple[str, str]:
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Neuroeducación"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Lección 1"})
    detalle = cliente.post(f"/v1/cursos/{curso_id}/publicar").json()
    cliente.post("/v1/autenticacion/cerrar-sesion")
    return curso_id, detalle["modulos"][0]["lecciones"][0]["id"]


def test_conversacion_completa(cliente, crear_usuario, iniciar_sesion):
    curso_id, leccion_id = _curso(cliente, iniciar_sesion, crear_usuario)
    url = f"/v1/comunidad/cursos/{curso_id}/lecciones/{leccion_id}/mensajes"
    crear_usuario("ana@correo.com")
    crear_usuario("beto@correo.com")

    # Sin inscripción no se participa.
    iniciar_sesion("ana@correo.com")
    assert cliente.get(url).json()["codigo"] == "NO_INSCRITO"
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    assert cliente.post(url, json={"tipo": "pregunta", "contenido": " "}).status_code == 422

    creada = cliente.post(url, json={"tipo": "pregunta", "contenido": "  ¿Sirve para primaria?  "})
    assert creada.status_code == 201
    pregunta = creada.json()
    assert pregunta["contenido"] == "¿Sirve para primaria?"
    assert pregunta["puede_editar"] and pregunta["puede_borrar"] and not pregunta["resuelta"]
    cliente.post(url, json={"contenido": "Muy clara la lección."})

    # Otro estudiante responde; no puede editar ni borrar lo ajeno.
    cliente.post("/v1/autenticacion/cerrar-sesion")
    iniciar_sesion("beto@correo.com")
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    hilo = cliente.post(f"/v1/comunidad/mensajes/{pregunta['id']}/respuestas", json={"contenido": "Creo que sí."}).json()
    respuesta_beto = hilo["respuestas"][0]
    assert respuesta_beto["tipo"] == "respuesta" and not respuesta_beto["puede_destacar"]
    assert cliente.put(f"/v1/comunidad/mensajes/{pregunta['id']}", json={"contenido": "otro"}).status_code == 403
    assert cliente.delete(f"/v1/comunidad/mensajes/{pregunta['id']}").status_code == 403
    assert cliente.put(f"/v1/comunidad/mensajes/{respuesta_beto['id']}/destacada", json={"destacada": True}).status_code == 403

    # Pendiente para la docente: nadie del curso ha respondido.
    cliente.post("/v1/autenticacion/cerrar-sesion")
    iniciar_sesion("laura@correo.com")
    pendientes = cliente.get("/v1/comunidad/preguntas-pendientes").json()
    assert pendientes["total"] == 1
    assert pendientes["preguntas"][0]["leccion_titulo"] == "Lección 1"
    assert pendientes["preguntas"][0]["total_respuestas"] == 1

    # La docente responde (responder a una respuesta cuelga de la misma raíz) y deja de estar pendiente.
    hilo = cliente.post(
        f"/v1/comunidad/mensajes/{respuesta_beto['id']}/respuestas", json={"contenido": "Sí, con pausas activas."}
    ).json()
    assert hilo["id"] == pregunta["id"] and len(hilo["respuestas"]) == 2
    docente = hilo["respuestas"][1]
    assert docente["autor"]["es_docente_del_curso"] and docente["puede_destacar"]
    assert cliente.get("/v1/comunidad/preguntas-pendientes").json()["total"] == 0

    conversacion = cliente.get(url).json()
    assert conversacion["puede_moderar"] and conversacion["total"] == 2
    assert [m["tipo"] for m in conversacion["mensajes"]] == ["comentario", "pregunta"]
    assert all(m["puede_borrar"] for m in conversacion["mensajes"])

    # Solo una destacada por pregunta.
    destacar = lambda mensaje_id: cliente.put(  # noqa: E731
        f"/v1/comunidad/mensajes/{mensaje_id}/destacada", json={"destacada": True}
    ).json()
    hilo = destacar(respuesta_beto["id"])
    assert hilo["resuelta"] and [r["destacada"] for r in hilo["respuestas"]] == [True, False]
    hilo = destacar(docente["id"])
    assert [r["destacada"] for r in hilo["respuestas"]] == [False, True]
    comentario_id = conversacion["mensajes"][0]["id"]
    assert cliente.put(f"/v1/comunidad/mensajes/{comentario_id}/destacada", json={"destacada": True}).status_code == 409

    # La autora edita; la docente modera.
    cliente.post("/v1/autenticacion/cerrar-sesion")
    iniciar_sesion("ana@correo.com")
    editada = cliente.put(f"/v1/comunidad/mensajes/{pregunta['id']}", json={"contenido": "¿Sirve en primaria?"}).json()
    assert editada["contenido"] == "¿Sirve en primaria?" and editada["editado_en"] is not None
    assert cliente.get("/v1/comunidad/preguntas-pendientes").status_code == 403

    cliente.post("/v1/autenticacion/cerrar-sesion")
    iniciar_sesion("laura@correo.com")
    assert cliente.delete(f"/v1/comunidad/mensajes/{pregunta['id']}").status_code == 204
    conversacion = cliente.get(url).json()
    assert conversacion["total"] == 1 and conversacion["mensajes"][0]["tipo"] == "comentario"


def test_leccion_de_otro_curso(cliente, crear_usuario, iniciar_sesion):
    curso_id, leccion_id = _curso(cliente, iniciar_sesion, crear_usuario)
    iniciar_sesion("laura@correo.com")
    otro = cliente.post("/v1/cursos", json={"titulo": "Otro curso"}).json()["id"]
    assert cliente.get(f"/v1/comunidad/cursos/{otro}/lecciones/{leccion_id}/mensajes").status_code == 404
    assert cliente.get(f"/v1/comunidad/cursos/{curso_id}/lecciones/{leccion_id}/mensajes").status_code == 200
