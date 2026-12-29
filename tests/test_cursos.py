"""Pruebas del constructor de cursos, los co-docentes y el catálogo."""

import pytest

from models.autenticacion.usuario import RolUsuario

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.fixture
def docente(crear_usuario, iniciar_sesion):
    crear_usuario("doc@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("doc@correo.com")


def _crear_curso(cliente, **extra) -> dict:
    datos = {"titulo": "Inclusión en el aula", "resumen": "Estrategias prácticas", "audiencia": "todos", **extra}
    respuesta = cliente.post("/v1/cursos", json=datos)
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def _curso_con_leccion(cliente, **extra) -> dict:
    curso = _crear_curso(cliente, **extra)
    curso = cliente.post(f"/v1/cursos/{curso['id']}/modulos", json={"titulo": "Módulo 1"}).json()
    modulo_id = curso["modulos"][0]["id"]
    return cliente.post(
        f"/v1/cursos/{curso['id']}/modulos/{modulo_id}/lecciones",
        json={"titulo": "Lección 1", "contenido": "Hola", "url_video": VIDEO},
    ).json()


def test_estudiante_no_puede_crear_cursos(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("est@correo.com")
    iniciar_sesion("est@correo.com")
    assert cliente.post("/v1/cursos", json={"titulo": "Mi curso"}).status_code == 403


def test_docente_construye_curso_completo(cliente, docente):
    curso = _crear_curso(cliente)
    assert curso["estado"] == "borrador"
    assert curso["mi_rol"] == "propietario"
    curso_id = curso["id"]

    # Publicar sin contenido no se permite.
    assert cliente.post(f"/v1/cursos/{curso_id}/publicar").json()["codigo"] == "CURSO_INCOMPLETO"

    curso = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo A"}).json()
    curso = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo B"}).json()
    modulo_a, modulo_b = (m["id"] for m in curso["modulos"])

    leccion = {
        "titulo": "Neuroplasticidad",
        "contenido": "Texto de la lección",
        "url_video": "https://youtu.be/dQw4w9WgXcQ",
        "duracion_minutos": 12,
        "recursos": [{"titulo": "Lectura", "url": "https://ejemplo.com/lectura.pdf"}],
    }
    curso = cliente.post(f"/v1/cursos/{curso_id}/modulos/{modulo_a}/lecciones", json=leccion).json()
    creada = curso["modulos"][0]["lecciones"][0]
    assert creada["video_youtube_id"] == "dQw4w9WgXcQ"
    assert creada["recursos"][0]["titulo"] == "Lectura"

    # Editar: quitar el video y reemplazar los recursos.
    curso = cliente.patch(
        f"/v1/cursos/{curso_id}/lecciones/{creada['id']}", json={"url_video": None, "recursos": []}
    ).json()
    editada = curso["modulos"][0]["lecciones"][0]
    assert editada["url_video"] is None and editada["recursos"] == []
    assert editada["titulo"] == "Neuroplasticidad"

    # Reordenar módulos.
    curso = cliente.put(f"/v1/cursos/{curso_id}/modulos/orden", json={"ids": [modulo_b, modulo_a]}).json()
    assert [m["titulo"] for m in curso["modulos"]] == ["Módulo B", "Módulo A"]
    assert cliente.put(f"/v1/cursos/{curso_id}/modulos/orden", json={"ids": [modulo_b]}).status_code == 422

    publicado = cliente.post(f"/v1/cursos/{curso_id}/publicar").json()
    assert publicado["estado"] == "publicado" and publicado["publicado_en"]

    lista = cliente.get("/v1/cursos").json()
    assert lista[0]["total_modulos"] == 2 and lista[0]["total_lecciones"] == 1

    curso = cliente.delete(f"/v1/cursos/{curso_id}/modulos/{modulo_a}").json()
    assert len(curso["modulos"]) == 1


def test_solo_youtube_y_enlaces_http(cliente, docente):
    curso = cliente.post(f"/v1/cursos/{_crear_curso(cliente)['id']}/modulos", json={"titulo": "Módulo"}).json()
    url = f"/v1/cursos/{curso['id']}/modulos/{curso['modulos'][0]['id']}/lecciones"
    vimeo = cliente.post(url, json={"titulo": "Video", "url_video": "https://vimeo.com/1234"})
    assert vimeo.status_code == 422
    recurso = cliente.post(url, json={"titulo": "Video", "recursos": [{"titulo": "x", "url": "javascript:alert(1)"}]})
    assert recurso.status_code == 422


def test_otro_docente_no_puede_editar(cliente, crear_usuario, iniciar_sesion, docente):
    curso = _crear_curso(cliente)
    crear_usuario("otro@correo.com", RolUsuario.DOCENTE)
    cliente.cookies.clear()
    iniciar_sesion("otro@correo.com")
    assert cliente.get(f"/v1/cursos/{curso['id']}").status_code == 403
    assert cliente.patch(f"/v1/cursos/{curso['id']}", json={"titulo": "Hackeado"}).status_code == 403
    assert cliente.get("/v1/cursos").json() == []


def test_co_docente_edita_pero_no_borra(cliente, crear_usuario, iniciar_sesion, correos, docente):
    curso = _crear_curso(cliente)
    crear_usuario("co@correo.com", RolUsuario.DOCENTE)
    crear_usuario("est@correo.com")

    estudiante = cliente.post(f"/v1/cursos/{curso['id']}/co-docentes", json={"correo": "est@correo.com"})
    assert estudiante.status_code == 409
    assert cliente.post(f"/v1/cursos/{curso['id']}/co-docentes", json={"correo": "doc@correo.com"}).status_code == 409

    detalle = cliente.post(f"/v1/cursos/{curso['id']}/co-docentes", json={"correo": "co@correo.com"}).json()
    assert detalle["co_docentes"][0]["usuario"]["correo"] == "co@correo.com"
    assert correos[-1].destinatario == "co@correo.com"
    assert cliente.post(f"/v1/cursos/{curso['id']}/co-docentes", json={"correo": "co@correo.com"}).status_code == 409

    cliente.cookies.clear()
    iniciar_sesion("co@correo.com")
    mis_cursos = cliente.get("/v1/cursos").json()
    assert mis_cursos[0]["mi_rol"] == "co_docente"
    assert cliente.patch(f"/v1/cursos/{curso['id']}", json={"resumen": "Editado"}).json()["resumen"] == "Editado"
    assert cliente.delete(f"/v1/cursos/{curso['id']}").status_code == 403
    co_id = detalle["co_docentes"][0]["usuario"]["id"]
    assert cliente.delete(f"/v1/cursos/{curso['id']}/co-docentes/{co_id}").status_code == 403


def test_catalogo_filtra_por_audiencia(cliente, crear_usuario, iniciar_sesion, docente):
    para_docentes = _curso_con_leccion(cliente, titulo="Solo docentes", audiencia="docentes")
    para_todos = _curso_con_leccion(cliente, titulo="Para todos", audiencia="todos")
    borrador = _crear_curso(cliente, titulo="Borrador")
    # Un módulo vacío no se muestra en el catálogo.
    cliente.post(f"/v1/cursos/{para_todos['id']}/modulos", json={"titulo": "Módulo vacío"})
    for curso in (para_docentes, para_todos):
        cliente.post(f"/v1/cursos/{curso['id']}/publicar")

    titulos = {c["titulo"] for c in cliente.get("/v1/catalogo").json()["elementos"]}
    assert titulos == {"Solo docentes", "Para todos"}

    crear_usuario("est@correo.com")
    cliente.cookies.clear()
    iniciar_sesion("est@correo.com")
    catalogo = cliente.get("/v1/catalogo").json()
    assert [c["titulo"] for c in catalogo["elementos"]] == ["Para todos"]
    assert catalogo["elementos"][0]["total_lecciones"] == 1
    assert catalogo["elementos"][0]["total_modulos"] == 1

    detalle = cliente.get(f"/v1/catalogo/{para_todos['id']}").json()
    assert [m["titulo"] for m in detalle["modulos"]] == ["Módulo 1"]
    assert detalle["modulos"][0]["lecciones"][0] == {
        "id": detalle["modulos"][0]["lecciones"][0]["id"],
        "titulo": "Lección 1",
        "duracion_minutos": None,
        "tiene_cuestionario": False,
        "tiene_video": True,
    }
    assert cliente.get(f"/v1/catalogo/{para_docentes['id']}").status_code == 404
    assert cliente.get(f"/v1/catalogo/{borrador['id']}").status_code == 404


def test_admin_ve_y_borra_cualquier_curso(cliente, crear_usuario, iniciar_sesion, docente):
    curso = _crear_curso(cliente)
    crear_usuario("admin@correo.com", RolUsuario.ADMINISTRADOR)
    cliente.cookies.clear()
    iniciar_sesion("admin@correo.com")
    lista = cliente.get("/v1/cursos").json()
    assert lista[0]["mi_rol"] == "administrador"
    assert cliente.delete(f"/v1/cursos/{curso['id']}").status_code == 204
    assert cliente.get(f"/v1/cursos/{curso['id']}").status_code == 404


def test_portada_del_curso(cliente, docente, crear_usuario, iniciar_sesion, tmp_path, monkeypatch):
    import io

    from PIL import Image

    from controllers.perfiles import servicio_almacenamiento

    monkeypatch.setattr(servicio_almacenamiento, "directorio_media", lambda: tmp_path)
    curso = _curso_con_leccion(cliente)
    assert curso["portada_url"] is None

    salida = io.BytesIO()
    Image.new("RGB", (1600, 1600), (200, 90, 30)).save(salida, format="PNG")
    subida = cliente.put(f"/v1/cursos/{curso['id']}/portada", files={"archivo": ("p.png", salida.getvalue(), "image/png")})
    assert subida.status_code == 200, subida.text
    url = subida.json()["portada_url"]
    assert url and url.endswith(".webp")
    archivo = next(tmp_path.rglob("*.webp"))
    with Image.open(archivo) as imagen:
        assert imagen.size == (1280, 720)

    assert cliente.get("/v1/cursos").json()[0]["portada_url"] == url
    cliente.post(f"/v1/cursos/{curso['id']}/publicar")
    catalogo = cliente.get("/v1/catalogo").json()["elementos"]
    assert catalogo[0]["portada_url"] == url

    falsa = cliente.put(f"/v1/cursos/{curso['id']}/portada", files={"archivo": ("p.png", b"nada", "image/png")})
    assert falsa.status_code == 422

    crear_usuario("otro@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("otro@correo.com")
    ajena = cliente.delete(f"/v1/cursos/{curso['id']}/portada")
    assert ajena.status_code in (403, 404)

    iniciar_sesion("doc@correo.com")
    assert cliente.delete(f"/v1/cursos/{curso['id']}/portada").json()["portada_url"] is None
    assert not list(tmp_path.rglob("*.webp"))
