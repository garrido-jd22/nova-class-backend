"""Pruebas de las notificaciones de la campana: quién recibe qué y cómo se marcan leídas."""

from datetime import timedelta

from sqlalchemy import update

from models.autenticacion.usuario import RolUsuario
from models.seguimiento.inscripcion import Inscripcion
from utils.fechas import ahora_utc

MOTIVO = "Soy docente de primaria y quiero compartir mis cursos con la comunidad."
DOCENTE = "doc-avisos@correo.com"


def _avisos(cliente) -> dict:
    respuesta = cliente.get("/v1/notificaciones")
    assert respuesta.status_code == 200
    return respuesta.json()


def _tipos(cliente) -> list[str]:
    return [n["tipo"] for n in _avisos(cliente)["elementos"]]


def _curso_publicado(cliente, audiencia="todos", titulo="Aula inclusiva") -> tuple[str, str]:
    curso_id = cliente.post("/v1/cursos", json={"titulo": titulo, "audiencia": audiencia}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Lección 1"})
    assert cliente.post(f"/v1/cursos/{curso_id}/publicar").status_code == 200
    return curso_id, modulo


def test_admin_recibe_solo_solicitudes(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("admin-avisos@correo.com", RolUsuario.ADMINISTRADOR)
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    crear_usuario("padre@correo.com", RolUsuario.PADRE)

    iniciar_sesion("padre@correo.com")
    assert cliente.post("/v1/cuenta/solicitud-docente", json={"motivo": MOTIVO}).status_code == 201
    iniciar_sesion(DOCENTE)
    _curso_publicado(cliente)

    iniciar_sesion("admin-avisos@correo.com")
    avisos = _avisos(cliente)
    assert [n["tipo"] for n in avisos["elementos"]] == ["solicitud_docente"]
    assert avisos["no_leidas"] == 1 and avisos["elementos"][0]["enlace"] == "/admin/solicitudes"


def test_avisos_de_estudiantes_y_docentes(cliente, crear_usuario, iniciar_sesion, sesion_prueba):
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    crear_usuario("colega@correo.com", RolUsuario.DOCENTE)
    crear_usuario("est@correo.com")
    iniciar_sesion(DOCENTE)
    curso_id, modulo = _curso_publicado(cliente, audiencia="estudiantes")
    _curso_publicado(cliente, audiencia="docentes", titulo="Solo para docentes")
    # Volver a publicar no repite el aviso de curso nuevo.
    cliente.post(f"/v1/cursos/{curso_id}/despublicar")
    cliente.post(f"/v1/cursos/{curso_id}/publicar")

    iniciar_sesion("colega@correo.com")
    assert [n["titulo"] for n in _avisos(cliente)["elementos"]] == ["Nuevo curso: Solo para docentes"]

    iniciar_sesion("est@correo.com")
    assert _tipos(cliente) == ["curso_nuevo"]
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")

    # Contenido nuevo: un solo aviso por día aunque se agreguen varias lecciones.
    iniciar_sesion(DOCENTE)
    detalle = cliente.post(
        f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Prueba corta", "tipo": "cuestionario"}
    ).json()
    cuestionario_id = detalle["modulos"][0]["lecciones"][1]["id"]
    cliente.put(
        f"/v1/cursos/{curso_id}/lecciones/{cuestionario_id}/cuestionario",
        json={
            "puntaje_aprobacion": 100,
            "preguntas": [
                {
                    "enunciado": "¿Dos más dos?",
                    "opciones": [{"texto": "Cuatro", "es_correcta": True}, {"texto": "Cinco", "es_correcta": False}],
                }
            ],
        },
    )
    cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Otra"})

    iniciar_sesion("est@correo.com")
    assert _tipos(cliente) == ["curso_actualizado", "curso_nuevo"]
    aula = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()
    lecciones = aula["modulos"][0]["lecciones"]
    pregunta = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{cuestionario_id}/cuestionario").json()
    opciones = pregunta["preguntas"][0]["opciones"]
    incorrecta = next(o["id"] for o in opciones if o["texto"] == "Cinco")
    correcta = next(o["id"] for o in opciones if o["texto"] == "Cuatro")
    intento = f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{cuestionario_id}/cuestionario/intentos"
    respuesta = {"pregunta_id": pregunta["preguntas"][0]["id"]}
    cliente.post(intento, json={"respuestas": [{**respuesta, "opciones": [incorrecta]}]})
    cliente.post(intento, json={"respuestas": [{**respuesta, "opciones": [correcta]}]})
    for leccion in lecciones:
        if leccion["tipo"] == "leccion":
            cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{leccion['id']}/completada")

    iniciar_sesion(DOCENTE)
    avisos = _avisos(cliente)
    assert [n["tipo"] for n in avisos["elementos"]] == ["estudiante_aprobo", "estudiante_reprobo"]
    assert "no aprobó «Prueba corta»" in avisos["elementos"][1]["titulo"]

    # Marcar como leídas.
    cliente.post(f"/v1/notificaciones/{avisos['elementos'][0]['id']}/leida")
    assert _avisos(cliente)["no_leidas"] == 1
    assert cliente.post("/v1/notificaciones/leidas").status_code == 204
    assert _avisos(cliente)["no_leidas"] == 0

    # Recordatorio semanal si el curso quedó sin terminar y sin actividad.
    crear_usuario("lento@correo.com")
    iniciar_sesion("lento@correo.com")
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    assert "recordatorio_curso" not in _tipos(cliente)
    with sesion_prueba() as sesion:
        sesion.execute(update(Inscripcion).values(ultima_actividad=ahora_utc() - timedelta(days=9)))
        sesion.commit()
    assert _tipos(cliente).count("recordatorio_curso") == 1
    assert _tipos(cliente).count("recordatorio_curso") == 1


def test_mas_de_diez_inscritos(cliente, crear_usuario, iniciar_sesion):
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    iniciar_sesion(DOCENTE)
    curso_id, _ = _curso_publicado(cliente)
    for numero in range(11):
        crear_usuario(f"e{numero}@correo.com")
        iniciar_sesion(f"e{numero}@correo.com")
        cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
        if numero == 9:
            iniciar_sesion(DOCENTE)
            assert "inscritos_curso" not in _tipos(cliente)
    iniciar_sesion(DOCENTE)
    avisos = _avisos(cliente)["elementos"]
    assert [n["titulo"] for n in avisos] == ["Más de 10 estudiantes en Aula inclusiva"]
