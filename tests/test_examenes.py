"""Pruebas del examen escrito: entrega con archivos, revisión del docente y descarga privada."""

import io
import zipfile

import pytest

from controllers.perfiles import servicio_almacenamiento
from models.autenticacion.usuario import RolUsuario

DOCENTE = "doc-examen@correo.com"
ESTUDIANTE = "est-examen@correo.com"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _docx() -> bytes:
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        archivo.writestr("[Content_Types].xml", "<Types/>")
        archivo.writestr("word/document.xml", "<w:document/>")
    return salida.getvalue()


@pytest.fixture(autouse=True)
def privado_temporal(tmp_path, monkeypatch):
    monkeypatch.setattr(servicio_almacenamiento, "directorio_privado", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def curso_con_examen(cliente, crear_usuario, iniciar_sesion):
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    crear_usuario(ESTUDIANTE)
    iniciar_sesion(DOCENTE)
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Evaluación auténtica", "modo_ruta": "secuencial"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    base = f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones"
    cliente.post(base, json={"titulo": "Lectura", "contenido": "Lee esto"})
    detalle = cliente.post(
        base,
        json={
            "titulo": "Ensayo final",
            "tipo": "examen_escrito",
            "contenido": "Escribe un ensayo y adjunta tu plan de clase.",
            "adjuntos_obligatorios": True,
            "url_video": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        },
    ).json()
    lectura, examen = detalle["modulos"][0]["lecciones"]
    assert examen["tipo"] == "examen_escrito" and examen["adjuntos_obligatorios"] and examen["url_video"] is None
    assert cliente.post(f"/v1/cursos/{curso_id}/publicar").status_code == 200

    iniciar_sesion(ESTUDIANTE)
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    return {"curso_id": curso_id, "lectura": lectura["id"], "examen": examen["id"]}


def _entregar(cliente, datos, texto="Mi ensayo", archivos=()):
    return cliente.post(
        f"/v1/aprendizaje/cursos/{datos['curso_id']}/lecciones/{datos['examen']}/entregas",
        data={"texto": texto},
        files=[("archivos", archivo) for archivo in archivos],
    )


def _examen(aula: dict) -> dict:
    return next(l for m in aula["modulos"] for l in m["lecciones"] if l["tipo"] == "examen_escrito")


def test_flujo_completo_del_examen(cliente, curso_con_examen, iniciar_sesion, crear_usuario, privado_temporal):
    datos = curso_con_examen
    curso_id = datos["curso_id"]

    # Bloqueado hasta completar la lectura (curso secuencial).
    assert _entregar(cliente, datos, archivos=[("plan.pdf", PDF, "application/pdf")]).status_code == 409
    cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{datos['lectura']}/completada")

    # No se completa a mano, y pide archivos de verdad.
    marcar = cliente.put(f"/v1/aprendizaje/cursos/{curso_id}/lecciones/{datos['examen']}/completada")
    assert marcar.json()["codigo"] == "EXAMEN_PENDIENTE"
    assert _entregar(cliente, datos).json()["codigo"] == "ENTREGA_INVALIDA"
    falso = _entregar(cliente, datos, archivos=[("plan.pdf", b"no soy pdf", "application/pdf")])
    assert falso.status_code == 422
    assert _entregar(cliente, datos, archivos=[("plan.exe", PDF, "application/pdf")]).status_code == 422

    enviada = _entregar(cliente, datos, archivos=[("Plan de clase.pdf", PDF, "application/pdf")])
    assert enviada.status_code == 201, enviada.text
    entrega = _examen(enviada.json())["entrega"]
    assert entrega["estado"] == "pendiente" and entrega["archivos"][0]["nombre"] == "Plan de clase.pdf"
    assert _entregar(cliente, datos, archivos=[("b.pdf", PDF, "application/pdf")]).json()["codigo"] == "ENTREGA_NO_PERMITIDA"

    # El estudiante descarga su archivo; otro estudiante no.
    archivo_id = entrega["archivos"][0]["id"]
    descarga = cliente.get(f"/v1/entregas/archivos/{archivo_id}")
    assert descarga.status_code == 200 and descarga.content == PDF
    assert descarga.headers["content-type"] == "application/pdf"
    # También con URL firmada (la que usa el frontend, igual en local y en R2).
    firmada = cliente.get(f"/v1/entregas/archivos/{archivo_id}/url").json()["url"]
    adjunto = cliente.get(firmada.replace("http://localhost:8000", ""))
    assert adjunto.content == PDF and adjunto.headers["content-disposition"].startswith("attachment")
    crear_usuario("curioso@correo.com")
    iniciar_sesion("curioso@correo.com")
    assert cliente.get(f"/v1/entregas/archivos/{archivo_id}").status_code == 404
    assert cliente.get(f"/v1/entregas/archivos/{archivo_id}/url").status_code == 404
    assert cliente.get(f"/v1/cursos/{curso_id}/entregas").status_code == 403

    # El docente la ve y la desaprueba con un comentario.
    iniciar_sesion(DOCENTE)
    assert cliente.get(f"/v1/entregas/archivos/{archivo_id}").status_code == 200
    lista = cliente.get(f"/v1/cursos/{curso_id}/entregas").json()
    assert len(lista) == 1 and lista[0]["estudiante"]["correo"] == ESTUDIANTE and lista[0]["intento"] == 1
    revision = f"/v1/cursos/{curso_id}/entregas/{lista[0]['id']}/revision"
    assert cliente.post(revision, json={"aprobada": False}).status_code == 422
    rechazo = cliente.post(revision, json={"aprobada": False, "comentario": "Falta la bibliografía."})
    assert rechazo.json()["estado"] == "rechazada" and rechazo.json()["revisado_por"]
    assert cliente.post(revision, json={"aprobada": True}).json()["codigo"] == "ENTREGA_YA_REVISADA"

    # El estudiante ve el comentario y vuelve a entregar, ahora con un Word.
    iniciar_sesion(ESTUDIANTE)
    aula = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()
    assert _examen(aula)["entrega"]["comentario"] == "Falta la bibliografía."
    docx = ("plan.docx", _docx(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert _entregar(cliente, datos, texto="Con bibliografía", archivos=[docx]).status_code == 201

    iniciar_sesion(DOCENTE)
    pendientes = cliente.get(f"/v1/cursos/{curso_id}/entregas", params={"estado": "pendiente"}).json()
    assert len(pendientes) == 1 and pendientes[0]["intento"] == 2
    aprobada = cliente.post(f"/v1/cursos/{curso_id}/entregas/{pendientes[0]['id']}/revision", json={"aprobada": True})
    assert aprobada.json()["estado"] == "aprobada"

    iniciar_sesion(ESTUDIANTE)
    aula = cliente.get(f"/v1/aprendizaje/cursos/{curso_id}").json()
    assert _examen(aula)["completada"] and aula["progreso"]["completado"]
    revisiones = [n["titulo"] for n in cliente.get("/v1/notificaciones").json()["elementos"]]
    assert revisiones[:2] == ["Tu entrega de «Ensayo final» fue aprobada", "Tu entrega de «Ensayo final» fue desaprobada"]

    # Borrar el curso borra también los archivos privados.
    assert len(list(privado_temporal.rglob("*.*"))) == 2
    iniciar_sesion(DOCENTE)
    tipos = [n["tipo"] for n in cliente.get("/v1/notificaciones").json()["elementos"]]
    assert tipos == ["estudiante_aprobo", "entrega_por_revisar", "entrega_por_revisar"]
    assert cliente.delete(f"/v1/cursos/{curso_id}").status_code == 204
    assert not list(privado_temporal.rglob("*.*"))


def test_examen_con_adjuntos_opcionales(cliente, crear_usuario, iniciar_sesion):
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    crear_usuario(ESTUDIANTE)
    iniciar_sesion(DOCENTE)
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Curso libre"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo"}).json()["modulos"][0]["id"]
    detalle = cliente.post(
        f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Reflexión", "tipo": "examen_escrito"}
    ).json()
    examen = detalle["modulos"][0]["lecciones"][0]["id"]
    cliente.post(f"/v1/cursos/{curso_id}/publicar")

    iniciar_sesion(ESTUDIANTE)
    cliente.post(f"/v1/aprendizaje/cursos/{curso_id}")
    datos = {"curso_id": curso_id, "examen": examen}
    assert _entregar(cliente, datos, texto="  ").status_code == 422
    assert _entregar(cliente, datos, texto="Solo texto").status_code == 201


def test_cuestionario_sin_preguntas_no_se_publica(cliente, crear_usuario, iniciar_sesion):
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    iniciar_sesion(DOCENTE)
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Curso"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo"}).json()["modulos"][0]["id"]
    cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Repaso", "tipo": "cuestionario"})
    respuesta = cliente.post(f"/v1/cursos/{curso_id}/publicar")
    assert respuesta.status_code == 409 and "Repaso" in respuesta.json()["mensaje"]
