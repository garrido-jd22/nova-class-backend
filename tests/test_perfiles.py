"""Pruebas del perfil: datos, trayectoria, imágenes y visibilidad del perfil público."""

import io
from pathlib import Path

import pytest
from PIL import Image

from controllers.perfiles import servicio_almacenamiento
from models.autenticacion.usuario import RolUsuario

PERFIL = {
    "nombres": "Laura",
    "apellidos": "Gómez",
    "titular": "Docente de educación inclusiva",
    "descripcion": "Acompaño a docentes a diseñar clases para todos.",
    "anios_experiencia": 12,
    "formacion": [{"titulo": "Licenciatura en Educación Especial", "institucion": "UPN", "anio": 2012}],
    "certificaciones": [{"nombre": "DUA", "entidad": "CAST", "anio": 2020, "url": "https://cast.org/cert/123"}],
    "experiencia": [
        {"cargo": "Docente de apoyo", "institucion": "Colegio Nueva Esperanza", "anio_inicio": 2015, "anio_fin": None}
    ],
    "redes": [{"red": "linkedin", "url": "https://www.linkedin.com/in/laura"}],
}


@pytest.fixture(autouse=True)
def media_temporal(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(servicio_almacenamiento, "directorio_media", lambda: tmp_path)
    return tmp_path


def _imagen(formato: str = "PNG", tamano=(900, 600)) -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", tamano, (30, 90, 200)).save(salida, format=formato)
    return salida.getvalue()


def test_editar_mi_perfil(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")

    respuesta = cliente.put("/v1/cuenta/perfil", json=PERFIL)
    assert respuesta.status_code == 200
    perfil = respuesta.json()
    assert perfil["nombre_completo"] == "Laura Gómez"
    assert perfil["anios_experiencia"] == 12
    assert perfil["formacion"][0]["titulo"] == "Licenciatura en Educación Especial"
    assert perfil["certificaciones"][0]["url"] == "https://cast.org/cert/123"
    assert perfil["experiencia"][0]["anio_fin"] is None
    assert perfil["redes"] == [{"red": "linkedin", "url": "https://www.linkedin.com/in/laura"}]

    # Las listas se reemplazan, y las redes se pueden cambiar sin chocar con la restricción única.
    cambio = {**PERFIL, "formacion": [], "redes": [{"red": "linkedin", "url": "https://linkedin.com/in/otra"}]}
    perfil = cliente.put("/v1/cuenta/perfil", json=cambio).json()
    assert perfil["formacion"] == []
    assert perfil["redes"][0]["url"] == "https://linkedin.com/in/otra"
    assert cliente.get("/v1/cuenta/perfil").json()["correo"] == "laura@correo.com"


def test_validaciones_del_perfil(cliente, crear_usuario, iniciar_sesion):
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")
    redes_repetidas = {**PERFIL, "redes": PERFIL["redes"] * 2}
    assert cliente.put("/v1/cuenta/perfil", json=redes_repetidas).status_code == 422
    periodo = {**PERFIL, "experiencia": [{**PERFIL["experiencia"][0], "anio_fin": 2010}]}
    assert cliente.put("/v1/cuenta/perfil", json=periodo).status_code == 422
    enlace = {**PERFIL, "redes": [{"red": "x", "url": "javascript:alert(1)"}]}
    assert cliente.put("/v1/cuenta/perfil", json=enlace).status_code == 422


def test_foto_y_portada(cliente, crear_usuario, iniciar_sesion, media_temporal):
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")

    respuesta = cliente.put("/v1/cuenta/perfil/foto", files={"archivo": ("foto.png", _imagen(), "image/png")})
    assert respuesta.status_code == 200
    foto_url = respuesta.json()["foto_url"]
    assert foto_url.startswith("http://localhost:8000/media/perfiles/fotos/") and foto_url.endswith(".webp")
    guardada = media_temporal / foto_url.split("/media/")[1]
    with Image.open(guardada) as imagen:
        assert imagen.format == "WEBP" and imagen.size == (400, 400)
    assert cliente.get("/v1/cuenta/yo").json()["foto_url"] == foto_url

    # Al reemplazarla se borra la anterior.
    nueva = cliente.put("/v1/cuenta/perfil/foto", files={"archivo": ("f.jpg", _imagen("JPEG"), "image/jpeg")}).json()
    assert not guardada.exists()
    assert nueva["foto_url"] != foto_url

    portada = cliente.put("/v1/cuenta/perfil/portada", files={"archivo": ("p.png", _imagen(), "image/png")}).json()
    with Image.open(media_temporal / portada["portada_url"].split("/media/")[1]) as imagen:
        assert imagen.size == (1500, 500)

    falsa = cliente.put("/v1/cuenta/perfil/foto", files={"archivo": ("x.png", b"no soy una imagen", "image/png")})
    assert falsa.json()["codigo"] == "IMAGEN_INVALIDA"

    assert cliente.delete("/v1/cuenta/perfil/portada").json()["portada_url"] is None


def test_imagen_muy_pesada(cliente, crear_usuario, iniciar_sesion, monkeypatch):
    from controllers.perfiles import servicio_imagenes

    monkeypatch.setattr(servicio_imagenes, "limite_bytes", lambda: 100)
    crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("laura@correo.com")
    respuesta = cliente.put("/v1/cuenta/perfil/foto", files={"archivo": ("foto.png", _imagen(), "image/png")})
    assert respuesta.status_code == 413
    assert respuesta.json()["codigo"] == "IMAGEN_MUY_PESADA"


def test_perfil_publico(cliente, crear_usuario, iniciar_sesion):
    docente = crear_usuario("laura@correo.com", RolUsuario.DOCENTE)
    estudiante = crear_usuario("est@correo.com")
    otro = crear_usuario("otro@correo.com")

    iniciar_sesion("laura@correo.com")
    cliente.put("/v1/cuenta/perfil", json=PERFIL)
    curso = cliente.post("/v1/cursos", json={"titulo": "Neuroeducación"}).json()
    modulo = cliente.post(f"/v1/cursos/{curso['id']}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]
    cliente.post(f"/v1/cursos/{curso['id']}/modulos/{modulo['id']}/lecciones", json={"titulo": "Lección 1"})
    cliente.post(f"/v1/cursos/{curso['id']}/publicar")
    cliente.post("/v1/cursos", json={"titulo": "Borrador oculto"})
    cliente.post("/v1/autenticacion/cerrar-sesion")

    iniciar_sesion("est@correo.com")
    perfil = cliente.get(f"/v1/perfiles/{docente.id}").json()
    assert perfil["titular"] == "Docente de educación inclusiva"
    assert "correo" not in perfil
    assert [c["titulo"] for c in perfil["cursos"]] == ["Neuroeducación"]
    assert perfil["cursos"][0]["docente_id"] == str(docente.id)
    # El perfil de otro estudiante no es público, el propio sí.
    assert cliente.get(f"/v1/perfiles/{otro.id}").status_code == 404
    assert cliente.get(f"/v1/perfiles/{estudiante.id}").status_code == 200


def test_cerrar_sesion_borra_cookies_aunque_falle_la_base(cliente, crear_usuario, iniciar_sesion, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from routes.autenticacion import rutas_autenticacion

    crear_usuario("laura@correo.com")
    iniciar_sesion("laura@correo.com")

    def falla(*_):
        raise OperationalError("SELECT 1", {}, Exception("sin base"))

    monkeypatch.setattr(rutas_autenticacion, "cerrar_sesion", falla)
    respuesta = cliente.post("/v1/autenticacion/cerrar-sesion")
    assert respuesta.status_code == 204
    assert 'nc_acceso=""' in respuesta.headers.get("set-cookie", "")
