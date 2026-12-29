"""Pruebas de cuestionarios: edición del docente, intentos del estudiante y resultados."""

import pytest

from models.autenticacion.usuario import RolUsuario

DOCENTE = "doc-quiz@correo.com"


def _cuestionario(**cambios) -> dict:
    datos = {
        "instrucciones": "Responde con calma.",
        "puntaje_aprobacion": 60,
        "intentos_maximos": 2,
        "mostrar_respuestas": True,
        "preguntas": [
            {
                "enunciado": "¿Qué es la neuroplasticidad?",
                "tipo": "opcion_unica",
                "explicacion": "El cerebro cambia con la experiencia.",
                "opciones": [
                    {"texto": "La capacidad del cerebro para reorganizarse", "es_correcta": True},
                    {"texto": "Un tipo de neurona", "es_correcta": False},
                    {"texto": "Una teoría ya descartada", "es_correcta": False},
                ],
            },
            {
                "enunciado": "Las emociones influyen en el aprendizaje.",
                "tipo": "verdadero_falso",
                "opciones": [{"texto": "Verdadero", "es_correcta": True}, {"texto": "Falso", "es_correcta": False}],
            },
            {
                "enunciado": "¿Cuáles son principios del DUA?",
                "tipo": "opcion_multiple",
                "opciones": [
                    {"texto": "Múltiples formas de representación", "es_correcta": True},
                    {"texto": "Múltiples formas de acción y expresión", "es_correcta": True},
                    {"texto": "Una sola forma de evaluar", "es_correcta": False},
                ],
            },
        ],
    }
    datos.update(cambios)
    return datos


@pytest.fixture
def curso_con_cuestionario(cliente, crear_usuario, iniciar_sesion):
    """Curso secuencial publicado: Lección 1 con cuestionario y Lección 2 después."""

    def _crear(**cambios) -> dict:
        crear_usuario(DOCENTE, RolUsuario.DOCENTE)
        iniciar_sesion(DOCENTE)
        curso = cliente.post("/v1/cursos", json={"titulo": "Neuroeducación", "modo_ruta": "secuencial"}).json()
        curso_id = curso["id"]
        curso = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()
        modulo_id = curso["modulos"][0]["id"]
        cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo_id}/lecciones", json={"titulo": "Lección 1", "tipo": "cuestionario"})
        curso = cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo_id}/lecciones", json={"titulo": "Lección 2"}).json()
        l1, l2 = (leccion["id"] for leccion in curso["modulos"][0]["lecciones"])

        respuesta = cliente.put(f"/v1/cursos/{curso_id}/lecciones/{l1}/cuestionario", json=_cuestionario(**cambios))
        assert respuesta.status_code == 201
        cuestionario = respuesta.json()
        detalle = cliente.post(f"/v1/cursos/{curso_id}/publicar").json()
        assert detalle["modulos"][0]["lecciones"][0]["tiene_cuestionario"] is True
        cliente.post("/v1/autenticacion/cerrar-sesion")
        return {"curso_id": curso_id, "l1": l1, "l2": l2, "cuestionario": cuestionario}

    return _crear


def _respuestas(cuestionario_docente: dict, correctas: int) -> list[dict]:
    """Responde bien las primeras `correctas` preguntas y mal el resto."""
    respuestas = []
    for indice, pregunta in enumerate(cuestionario_docente["preguntas"]):
        buenas = [opcion["id"] for opcion in pregunta["opciones"] if opcion["es_correcta"]]
        malas = [opcion["id"] for opcion in pregunta["opciones"] if not opcion["es_correcta"]]
        respuestas.append({"pregunta_id": pregunta["id"], "opciones": buenas if indice < correctas else malas[:1]})
    return respuestas


def test_validaciones_del_docente(cliente, curso_con_cuestionario, iniciar_sesion):
    datos = curso_con_cuestionario()
    iniciar_sesion(DOCENTE)
    url = f"/v1/cursos/{datos['curso_id']}/lecciones/{datos['l2']}/cuestionario"

    assert cliente.get(url).status_code == 404
    dos_correctas = _cuestionario()
    dos_correctas["preguntas"][0]["opciones"][1]["es_correcta"] = True
    assert cliente.put(url, json=dos_correctas).status_code == 422
    vf_de_tres = _cuestionario()
    vf_de_tres["preguntas"][1]["opciones"].append({"texto": "Quizás", "es_correcta": False})
    assert cliente.put(url, json=vf_de_tres).status_code == 422
    assert cliente.put(url, json=_cuestionario(preguntas=[])).status_code == 422

    # Una lección normal no lleva cuestionario: el cuestionario es un elemento propio.
    rechazo = cliente.put(url, json=_cuestionario())
    assert rechazo.status_code == 409 and rechazo.json()["codigo"] == "TIPO_CONTENIDO_INVALIDO"
    detalle = cliente.get(f"/v1/cursos/{datos['curso_id']}").json()
    modulo_id = detalle["modulos"][0]["id"]
    detalle = cliente.post(
        f"/v1/cursos/{datos['curso_id']}/modulos/{modulo_id}/lecciones",
        json={"titulo": "Repaso", "tipo": "cuestionario", "url_video": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
    ).json()
    nuevo = detalle["modulos"][0]["lecciones"][-1]
    assert nuevo["tipo"] == "cuestionario" and nuevo["url_video"] is None and not nuevo["tiene_cuestionario"]
    url = f"/v1/cursos/{datos['curso_id']}/lecciones/{nuevo['id']}/cuestionario"

    # Reemplazar responde 200 y conserva solo las preguntas nuevas.
    assert cliente.put(url, json=_cuestionario()).status_code == 201
    reemplazo = cliente.put(url, json=_cuestionario(preguntas=_cuestionario()["preguntas"][:1]))
    assert reemplazo.status_code == 200
    assert len(reemplazo.json()["preguntas"]) == 1
    assert cliente.delete(url).status_code == 204
    assert cliente.get(url).status_code == 404


def test_estudiante_no_ve_respuestas_ni_entra_si_esta_bloqueada(cliente, curso_con_cuestionario, crear_usuario, iniciar_sesion):
    datos = curso_con_cuestionario()
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    curso_id = datos["curso_id"]
    url = f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{datos['l1']}/cuestionario"

    assert cliente.get(url).json()["codigo"] == "NO_INSCRITO"
    aula = cliente.post(f"/v1/aprendizaje/cursos/{curso_id}").json()
    assert aula["modulos"][0]["lecciones"][0]["tiene_cuestionario"] is True

    cuestionario = cliente.get(url).json()
    assert cuestionario["intentos_restantes"] == 2
    assert cuestionario["aprobado"] is False
    assert "es_correcta" not in str(cuestionario)

    # No se puede marcar a mano una lección con cuestionario sin aprobarlo.
    completar = cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{datos['l1']}/completada")
    assert completar.json()["codigo"] == "CUESTIONARIO_PENDIENTE"

    # Las respuestas deben pertenecer a la pregunta.
    preguntas = cuestionario["preguntas"]
    ajena = {"pregunta_id": preguntas[0]["id"], "opciones": [preguntas[1]["opciones"][0]["id"]]}
    assert cliente.post(f"{url}/intentos", json={"respuestas": [ajena]}).json()["codigo"] == "RESPUESTA_INVALIDA"
    doble = {"pregunta_id": preguntas[0]["id"], "opciones": [o["id"] for o in preguntas[0]["opciones"][:2]]}
    assert cliente.post(f"{url}/intentos", json={"respuestas": [doble]}).status_code == 422


def test_reprobar_aprobar_y_completar_leccion(cliente, curso_con_cuestionario, crear_usuario, iniciar_sesion):
    datos = curso_con_cuestionario()
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    curso_id = datos["curso_id"]
    url = f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{datos['l1']}/cuestionario"
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")

    # 1 de 3 = 33 %: reprueba y la lección 2 sigue bloqueada.
    intento = cliente.post(f"{url}/intentos", json={"respuestas": _respuestas(datos["cuestionario"], 1)})
    assert intento.status_code == 201
    cuerpo = intento.json()
    assert cuerpo["resultado"]["intento"]["puntaje"] == 33
    assert cuerpo["resultado"]["intento"]["aprobado"] is False
    assert cuerpo["leccion_completada"] is False
    assert cuerpo["cuestionario"]["intentos_restantes"] == 1
    primera = cuerpo["resultado"]["preguntas"][0]
    assert primera["correcta"] is True and primera["explicacion"] == "El cerebro cambia con la experiencia."
    assert cuerpo["resultado"]["preguntas"][2]["opciones_correctas"] is not None
    aula = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()
    assert aula["modulos"][0]["lecciones"][1]["bloqueada"] is True

    # Al volver, se ve la corrección del último intento.
    assert cliente.get(url).json()["ultimo_resultado"]["intento"]["puntaje"] == 33

    # 2 de 3 = 67 % ≥ 60 %: aprueba y la lección se completa sola.
    cuerpo = cliente.post(f"{url}/intentos", json={"respuestas": _respuestas(datos["cuestionario"], 2)}).json()
    assert cuerpo["resultado"]["intento"]["aprobado"] is True
    assert cuerpo["leccion_completada"] is True
    assert cuerpo["cuestionario"]["mejor_puntaje"] == 67
    aula = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()
    assert aula["modulos"][0]["lecciones"][0]["completada"] is True
    assert aula["modulos"][0]["lecciones"][1]["bloqueada"] is False

    # Sin intentos restantes.
    sin_intentos = cliente.post(f"{url}/intentos", json={"respuestas": _respuestas(datos["cuestionario"], 3)})
    assert sin_intentos.json()["codigo"] == "SIN_INTENTOS"

    # El docente ve los resultados.
    cliente.post("/v1/autenticacion/cerrar-sesion")
    iniciar_sesion(DOCENTE)
    resultados = cliente.get(f"/v1/cursos/{curso_id}/lecciones/{datos['l1']}/cuestionario/resultados").json()
    assert resultados["total_inscritos"] == 1
    assert resultados["presentaron"] == 1 and resultados["aprobaron"] == 1
    assert resultados["estudiantes"][0]["intentos"] == 2
    assert resultados["estudiantes"][0]["mejor_puntaje"] == 67
    docente = cliente.get(f"/v1/cursos/{curso_id}/lecciones/{datos['l1']}/cuestionario").json()
    assert docente["total_intentos"] == 2


def test_sin_mostrar_respuestas(cliente, curso_con_cuestionario, crear_usuario, iniciar_sesion):
    datos = curso_con_cuestionario(mostrar_respuestas=False, intentos_maximos=None)
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    curso_id = datos["curso_id"]
    url = f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{datos['l1']}/cuestionario"
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")

    cuerpo = cliente.post(f"{url}/intentos", json={"respuestas": _respuestas(datos["cuestionario"], 0)}).json()
    assert cuerpo["cuestionario"]["intentos_restantes"] is None
    for pregunta in cuerpo["resultado"]["preguntas"]:
        assert pregunta["opciones_correctas"] is None
        assert pregunta["explicacion"] is None


def test_otro_docente_no_edita_el_cuestionario(cliente, curso_con_cuestionario, crear_usuario, iniciar_sesion):
    datos = curso_con_cuestionario()
    crear_usuario("otro@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("otro@correo.com")
    url = f"/v1/cursos/{datos['curso_id']}/lecciones/{datos['l1']}/cuestionario"
    assert cliente.get(url).status_code == 403
    assert cliente.put(url, json=_cuestionario()).status_code == 403
