"""Pruebas del reporte del curso y sus alertas tempranas."""

from datetime import timedelta

from models.autenticacion.usuario import RolUsuario
from models.seguimiento.inscripcion import Inscripcion
from utils.fechas import ahora_utc


def test_reporte_con_alertas(cliente, crear_usuario, iniciar_sesion, sesion_prueba):
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Neuroeducación", "modo_ruta": "libre"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Lección 1"})
    detalle = cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Examen", "tipo": "cuestionario"}).json()
    l1, examen = [l["id"] for l in detalle["modulos"][0]["lecciones"]]
    cliente.put(
        f"/v1/cursos/{curso_id}/lecciones/{examen}/cuestionario",
        json={
            "puntaje_aprobacion": 50,
            "preguntas": [
                {
                    "enunciado": "Pregunta fácil",
                    "tipo": "verdadero_falso",
                    "opciones": [{"texto": "Verdadero", "es_correcta": True}, {"texto": "Falso"}],
                },
                {
                    "enunciado": "Pregunta difícil",
                    "tipo": "verdadero_falso",
                    "opciones": [{"texto": "Verdadero"}, {"texto": "Falso", "es_correcta": True}],
                },
            ],
        },
    )
    cliente.post(f"/v1/cursos/{curso_id}/publicar")
    cliente.post("/v1/autenticacion/cerrar-sesion")

    # Tres estudiantes responden: todos aciertan la fácil y fallan la difícil.
    for correo in ("a@correo.com", "b@correo.com", "c@correo.com"):
        crear_usuario(correo)
        iniciar_sesion(correo)
        cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
        cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{l1}/completada")
        preguntas = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{examen}/cuestionario").json()["preguntas"]
        verdadero = [next(o["id"] for o in p["opciones"] if o["texto"] == "Verdadero") for p in preguntas]
        cliente.post(
            f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{examen}/cuestionario/intentos",
            json={"respuestas": [{"pregunta_id": p["id"], "opciones": [v]} for p, v in zip(preguntas, verdadero)]},
        )
        cliente.post("/v1/autenticacion/cerrar-sesion")

    # Un cuarto estudiante se inscribió hace un mes y no volvió.
    crear_usuario("d@correo.com")
    iniciar_sesion("d@correo.com")
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    cliente.post("/v1/autenticacion/cerrar-sesion")
    with sesion_prueba() as sesion:
        for inscripcion in sesion.query(Inscripcion).all():
            if inscripcion.usuario.correo == "d@correo.com":
                inscripcion.ultima_actividad = ahora_utc() - timedelta(days=30)
        sesion.commit()

    # Un estudiante no ve el reporte.
    iniciar_sesion("a@correo.com")
    assert cliente.get(f"/v1/cursos/{curso_id}/reporte").status_code == 403
    cliente.post("/v1/autenticacion/cerrar-sesion")

    iniciar_sesion("laura@correo.com")
    reporte = cliente.get(f"/v1/cursos/{curso_id}/reporte").json()
    resumen = reporte["resumen"]
    assert resumen["inscritos"] == 4 and resumen["activos_7_dias"] == 3
    assert resumen["completaron"] == 3 and resumen["progreso_promedio"] == 75

    assert [(l["titulo"], l["completaron"], l["porcentaje"]) for l in reporte["lecciones"]] == [
        ("Lección 1", 3, 75),
        ("Examen", 3, 75),
    ]
    cuestionario = reporte["cuestionarios"][0]
    assert cuestionario["presentaron"] == 3 and cuestionario["aprobaron"] == 3
    assert cuestionario["promedio_mejor_puntaje"] == 50
    assert [(p["enunciado"], p["porcentaje_acierto"], p["dificil"]) for p in cuestionario["preguntas"]] == [
        ("Pregunta fácil", 100, False),
        ("Pregunta difícil", 0, True),
    ]

    primero = reporte["estudiantes"][0]
    assert primero["inactivo"] and primero["dias_sin_actividad"] >= 30 and primero["porcentaje"] == 0
    assert sum(1 for e in reporte["estudiantes"] if e["inactivo"]) == 1
