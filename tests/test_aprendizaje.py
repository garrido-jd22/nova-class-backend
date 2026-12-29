"""Pruebas de inscripción, aula y progreso del estudiante."""

import pytest

from models.autenticacion.usuario import RolUsuario

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.fixture
def curso_publicado(cliente, crear_usuario, iniciar_sesion):
    """Crea con un docente un curso de 2 módulos y 3 lecciones, lo publica y cierra la sesión."""

    def _crear(audiencia: str = "todos", modo_ruta: str = "libre") -> dict:
        crear_usuario(f"doc-{audiencia}-{modo_ruta}@correo.com", RolUsuario.DOCENTE)
        iniciar_sesion(f"doc-{audiencia}-{modo_ruta}@correo.com")
        curso = cliente.post(
            "/v1/cursos", json={"titulo": "Neuroeducación", "audiencia": audiencia, "modo_ruta": modo_ruta}
        ).json()
        curso_id = curso["id"]
        cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"})
        curso = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 2"}).json()
        m1, m2 = (m["id"] for m in curso["modulos"])
        cliente.post(f"/v1/cursos/{curso_id}/modulos/{m1}/lecciones", json={"titulo": "Lección 1", "url_video": VIDEO})
        cliente.post(f"/v1/cursos/{curso_id}/modulos/{m1}/lecciones", json={"titulo": "Lección 2", "contenido": "Texto"})
        cliente.post(f"/v1/cursos/{curso_id}/modulos/{m2}/lecciones", json={"titulo": "Lección 3"})
        # Un módulo vacío no se muestra al estudiante.
        cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo vacío"})
        publicado = cliente.post(f"/v1/cursos/{curso_id}/publicar").json()
        assert publicado["estado"] == "publicado"
        cliente.post("/v1/autenticacion/cerrar-sesion")
        return publicado

    return _crear


@pytest.fixture
def estudiante(crear_usuario, iniciar_sesion):
    def _entrar(correo: str = "est@correo.com"):
        crear_usuario(correo)
        iniciar_sesion(correo)

    return _entrar


def _lecciones(aula: dict) -> list[dict]:
    return [leccion for modulo in aula["modulos"] for leccion in modulo["lecciones"]]


def test_inscripcion_y_progreso_libre(cliente, curso_publicado, estudiante):
    curso = curso_publicado()
    estudiante()
    curso_id = curso["id"]

    # Sin inscripción no hay aula.
    assert cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()["codigo"] == "NO_INSCRITO"
    assert cliente.get(f"/v1/catalogo/{curso_id}").json()["inscrito"] is False

    respuesta = cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    assert respuesta.status_code == 201
    aula = respuesta.json()
    assert len(aula["modulos"]) == 2
    lecciones = _lecciones(aula)
    assert [leccion["titulo"] for leccion in lecciones] == ["Lección 1", "Lección 2", "Lección 3"]
    assert lecciones[0]["video_youtube_id"] == "dQw4w9WgXcQ"
    assert aula["progreso"] == {"lecciones_completadas": 0, "total_lecciones": 3, "porcentaje": 0, "completado": False}
    assert aula["siguiente_leccion_id"] == lecciones[0]["id"]

    # Repetir la inscripción no la duplica.
    assert cliente.post(f"/v1/aprendizaje/cursos/{curso_id}").status_code == 201
    assert len(cliente.get("/v1/aprendizaje").json()) == 1
    assert cliente.get(f"/v1/catalogo/{curso_id}").json()["inscrito"] is True

    # En modo libre se puede completar cualquier lección.
    aula = cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{lecciones[2]['id']}/completada").json()
    assert aula["progreso"]["lecciones_completadas"] == 1
    assert aula["progreso"]["porcentaje"] == 33
    assert aula["siguiente_leccion_id"] == lecciones[0]["id"]

    for leccion in lecciones[:2]:
        aula = cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{leccion['id']}/completada").json()
    assert aula["progreso"]["completado"] is True and aula["progreso"]["porcentaje"] == 100
    assert aula["siguiente_leccion_id"] is None

    # Desmarcar.
    aula = cliente.delete(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{lecciones[1]['id']}/completada").json()
    assert aula["progreso"]["lecciones_completadas"] == 2
    assert _lecciones(aula)[1]["completada"] is False

    resumen = cliente.get("/v1/aprendizaje").json()[0]
    assert resumen["curso"]["titulo"] == "Neuroeducación"
    assert resumen["curso"]["total_lecciones"] == 3 and resumen["curso"]["total_modulos"] == 2
    assert resumen["progreso"]["porcentaje"] == 67
    assert resumen["siguiente_leccion_id"] == lecciones[1]["id"]

    # Cancelar la inscripción borra el progreso.
    assert cliente.delete(f"/v1/aprendizaje/cursos/{curso_id}").status_code == 204
    assert cliente.get("/v1/aprendizaje").json() == []
    aula = cliente.post(f"/v1/aprendizaje/cursos/{curso_id}").json()
    assert aula["progreso"]["lecciones_completadas"] == 0


def test_modo_secuencial_bloquea_lecciones(cliente, curso_publicado, estudiante):
    curso = curso_publicado(modo_ruta="secuencial")
    assert curso["modo_ruta"] == "secuencial"
    estudiante()
    aula = cliente.post(f"/v1/aprendizaje/cursos/{curso['id']}").json()
    l1, l2, l3 = _lecciones(aula)
    assert (l1["bloqueada"], l2["bloqueada"], l3["bloqueada"]) == (False, True, True)
    # Una lección bloqueada no expone su contenido.
    assert l2["contenido"] == "" and l2["recursos"] == []

    base = f"/v1/aprendizaje/cursos/{curso['id']}/lecciones"
    bloqueo = cliente.put(f"{base}/{l3['id']}/completada")
    assert bloqueo.status_code == 409 and bloqueo.json()["codigo"] == "LECCION_BLOQUEADA"

    aula = cliente.put(f"{base}/{l1['id']}/completada").json()
    l1, l2, l3 = _lecciones(aula)
    assert (l2["bloqueada"], l3["bloqueada"]) == (False, True)
    assert l2["contenido"] == "Texto"


def test_audiencia_y_docentes_del_curso(cliente, curso_publicado, crear_usuario, iniciar_sesion, estudiante):
    solo_docentes = curso_publicado(audiencia="docentes")

    # Un estudiante no ve ni puede inscribirse en un curso solo para docentes.
    estudiante()
    assert cliente.post(f"/v1/aprendizaje/cursos/{solo_docentes['id']}").status_code == 404
    cliente.post("/v1/autenticacion/cerrar-sesion")

    # Otro docente sí puede.
    crear_usuario("otro-doc@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("otro-doc@correo.com")
    assert cliente.post(f"/v1/aprendizaje/cursos/{solo_docentes['id']}").status_code == 201
    cliente.post("/v1/autenticacion/cerrar-sesion")

    # El propietario no puede inscribirse en su propio curso.
    iniciar_sesion("doc-docentes-libre@correo.com")
    detalle = cliente.get(f"/v1/catalogo/{solo_docentes['id']}").json()
    assert detalle["es_docente_del_curso"] is True
    respuesta = cliente.post(f"/v1/aprendizaje/cursos/{solo_docentes['id']}")
    assert respuesta.status_code == 409 and respuesta.json()["codigo"] == "DOCENTE_DEL_CURSO"


def test_curso_despublicado_sale_de_mi_aprendizaje(cliente, curso_publicado, estudiante, iniciar_sesion):
    curso = curso_publicado()
    estudiante()
    cliente.post(f"/v1/aprendizaje/cursos/{curso['id']}")
    cliente.post("/v1/autenticacion/cerrar-sesion")

    iniciar_sesion("doc-todos-libre@correo.com")
    assert cliente.post(f"/v1/cursos/{curso['id']}/despublicar").status_code == 200
    cliente.post("/v1/autenticacion/cerrar-sesion")

    iniciar_sesion("est@correo.com")
    assert cliente.get("/v1/aprendizaje").json() == []
    assert cliente.get(f"/v1/aprendizaje/cursos/{curso['id']}").status_code == 404


def test_progreso_se_ajusta_si_cambia_el_contenido(cliente, curso_publicado, estudiante, iniciar_sesion):
    curso = curso_publicado()
    estudiante()
    aula = cliente.post(f"/v1/aprendizaje/cursos/{curso['id']}").json()
    primera = _lecciones(aula)[0]["id"]
    cliente.put(f"/v1/aprendizaje/cursos/{curso['id']}/lecciones/{primera}/completada")
    cliente.post("/v1/autenticacion/cerrar-sesion")

    # El docente agrega una lección más.
    iniciar_sesion("doc-todos-libre@correo.com")
    modulo = curso["modulos"][0]["id"]
    cliente.post(f"/v1/cursos/{curso['id']}/modulos/{modulo}/lecciones", json={"titulo": "Lección nueva"})
    cliente.post("/v1/autenticacion/cerrar-sesion")

    iniciar_sesion("est@correo.com")
    progreso = cliente.get(f"/v1/aprendizaje/cursos/{curso['id']}").json()["progreso"]
    assert progreso == {"lecciones_completadas": 1, "total_lecciones": 4, "porcentaje": 25, "completado": False}
