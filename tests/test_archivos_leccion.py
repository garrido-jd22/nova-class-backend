"""Materiales PDF y videos de lección: subida directa, confirmación, permisos y vista firmada.

Se prueba el modo local completo (subida PUT real al backend) y el modo R2 con un S3 simulado.
"""

import pytest

from config import obtener_configuracion
from controllers.almacenamiento import r2
from controllers.perfiles import servicio_almacenamiento
from models.autenticacion.usuario import RolUsuario

DOCENTE = "doc-archivos@correo.com"
ESTUDIANTE = "est-archivos@correo.com"
AJENO = "ajeno-archivos@correo.com"
PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


@pytest.fixture(autouse=True)
def privado_temporal(tmp_path, monkeypatch):
    monkeypatch.setattr(servicio_almacenamiento, "directorio_privado", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def curso(cliente, crear_usuario, iniciar_sesion):
    crear_usuario(DOCENTE, RolUsuario.DOCENTE)
    crear_usuario(ESTUDIANTE)
    crear_usuario(AJENO)
    iniciar_sesion(DOCENTE)
    curso_id = cliente.post("/v1/cursos", json={"titulo": "Neuroeducación", "modo_ruta": "libre"}).json()["id"]
    modulo = cliente.post(f"/v1/cursos/{curso_id}/modulos", json={"titulo": "Módulo 1"}).json()["modulos"][0]["id"]
    detalle = cliente.post(
        f"/v1/cursos/{curso_id}/modulos/{modulo}/lecciones", json={"titulo": "Lectura", "contenido": "Hola"}
    ).json()
    leccion = detalle["modulos"][0]["lecciones"][0]["id"]
    return {"curso_id": curso_id, "leccion": leccion, "base": f"/v1/cursos/{curso_id}/lecciones/{leccion}/archivos"}


def _pedir(cliente, curso, tipo="material", mime="application/pdf", contenido=PDF, titulo="Guía"):
    return cliente.post(
        curso["base"],
        json={"tipo": tipo, "titulo": titulo, "nombre": "guía de clase.pdf", "tipo_mime": mime, "tamano_bytes": len(contenido)},
    )


def _subir_local(cliente, subida, contenido):
    url = subida["url_subida"].replace(obtener_configuracion().url_backend_limpia, "")
    return cliente.put(url, content=contenido, headers=subida["cabeceras"])


def test_flujo_local_pdf_y_video(cliente, curso, iniciar_sesion):
    subida = _pedir(cliente, curso).json()
    assert subida["metodo"] == "PUT" and subida["cabeceras"] == {"Content-Type": "application/pdf"}
    # Antes de confirmar no aparece en el curso.
    assert cliente.get(f"/v1/cursos/{curso['curso_id']}").json()["modulos"][0]["lecciones"][0]["archivos"] == []
    # Confirmar antes de subir avisa que falta el archivo.
    confirmar = f"{curso['base']}/{subida['archivo_id']}/confirmar"
    assert cliente.post(confirmar).json()["codigo"] == "ARCHIVO_NO_SUBIDO"

    assert _subir_local(cliente, subida, PDF).status_code == 200
    detalle = cliente.post(confirmar).json()
    archivo = detalle["modulos"][0]["lecciones"][0]["archivos"][0]
    assert archivo["tipo"] == "material" and archivo["titulo"] == "Guía" and archivo["tamano_bytes"] == len(PDF)

    video = _pedir(cliente, curso, tipo="video", mime="video/mp4", contenido=MP4, titulo="Clase grabada").json()
    assert _subir_local(cliente, video, MP4).status_code == 200
    assert cliente.post(f"{curso['base']}/{video['archivo_id']}/confirmar").status_code == 200
    assert cliente.post(f"/v1/cursos/{curso['curso_id']}/publicar").status_code == 200

    # El estudiante inscrito ve ambos y obtiene una URL inline que sirve el archivo.
    iniciar_sesion(ESTUDIANTE)
    aula = cliente.post(f"/v1/aprendizaje/cursos/{curso['curso_id']}").json()
    archivos = aula["modulos"][0]["lecciones"][0]["archivos"]
    assert [a["tipo"] for a in archivos] == ["material", "video"]
    ver = cliente.get(f"/v1/archivos-leccion/{archivos[0]['id']}/url").json()
    respuesta = cliente.get(ver["url"].replace(obtener_configuracion().url_backend_limpia, ""))
    assert respuesta.status_code == 200 and respuesta.content == PDF
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.headers["content-disposition"].startswith("inline")

    # El video responde a Range, para poder adelantarlo.
    url_video = cliente.get(f"/v1/archivos-leccion/{archivos[1]['id']}/url").json()["url"]
    parcial = cliente.get(url_video.replace(obtener_configuracion().url_backend_limpia, ""), headers={"Range": "bytes=0-9"})
    assert parcial.status_code == 206 and parcial.content == MP4[:10]

    # Quien no está inscrito no sabe que existe.
    iniciar_sesion(AJENO)
    assert cliente.get(f"/v1/archivos-leccion/{archivos[0]['id']}/url").status_code == 404


def test_valida_formato_tamano_y_firma(cliente, curso, privado_temporal):
    assert _pedir(cliente, curso, mime="application/msword").json()["codigo"] == "ARCHIVO_INVALIDO"
    assert _pedir(cliente, curso, tipo="video", mime="application/pdf").json()["codigo"] == "ARCHIVO_INVALIDO"
    enorme = cliente.post(
        curso["base"],
        json={"tipo": "material", "titulo": "x", "nombre": "x.pdf", "tipo_mime": "application/pdf", "tamano_bytes": 10**10},
    )
    assert enorme.status_code == 413

    # Un archivo que dice ser PDF y no lo es se rechaza y se borra.
    falso = b"MZ" + b"\x00" * (len(PDF) - 2)
    subida = _pedir(cliente, curso, contenido=falso).json()
    assert _subir_local(cliente, subida, falso).status_code == 200
    rechazo = cliente.post(f"{curso['base']}/{subida['archivo_id']}/confirmar")
    assert rechazo.json()["codigo"] == "ARCHIVO_INVALIDO"
    assert not any(p.is_file() for p in privado_temporal.rglob("*"))

    # La URL de subida no acepta más bytes de los autorizados ni otro tipo.
    subida = _pedir(cliente, curso).json()
    assert _subir_local(cliente, subida, PDF + b"extra").status_code == 413
    url = subida["url_subida"].replace(obtener_configuracion().url_backend_limpia, "")
    assert cliente.put(url, content=PDF, headers={"Content-Type": "text/html"}).status_code == 400
    assert cliente.put("/v1/archivos/local/token-falso", content=PDF).status_code == 403


def test_borrar_archivo_leccion_y_curso_limpia_el_almacenamiento(cliente, curso, privado_temporal):
    ids = []
    for _ in range(2):
        subida = _pedir(cliente, curso).json()
        _subir_local(cliente, subida, PDF)
        cliente.post(f"{curso['base']}/{subida['archivo_id']}/confirmar")
        ids.append(subida["archivo_id"])
    assert len([p for p in privado_temporal.rglob("*") if p.is_file()]) == 2

    detalle = cliente.delete(f"{curso['base']}/{ids[0]}").json()
    assert len(detalle["modulos"][0]["lecciones"][0]["archivos"]) == 1
    assert len([p for p in privado_temporal.rglob("*") if p.is_file()]) == 1

    assert cliente.delete(f"/v1/cursos/{curso['curso_id']}").status_code == 204
    assert not any(p.is_file() for p in privado_temporal.rglob("*"))


def test_solo_docentes_del_curso_suben(cliente, curso, iniciar_sesion, crear_usuario):
    crear_usuario("otro-doc@correo.com", RolUsuario.DOCENTE)
    iniciar_sesion("otro-doc@correo.com")
    assert _pedir(cliente, curso).status_code == 403
    iniciar_sesion(ESTUDIANTE)
    assert _pedir(cliente, curso).status_code == 403


# --------------------------
# Modo R2 (S3 simulado con moto)
# --------------------------
@pytest.fixture
def modo_r2(monkeypatch):
    moto = pytest.importorskip("moto")
    variables = {
        "ALMACENAMIENTO": "r2",
        "R2_ACCOUNT_ID": "cuenta",
        "R2_ACCESS_KEY_ID": "llave",
        "R2_SECRET_ACCESS_KEY": "secreto",
        "R2_BUCKET_PUBLICO": "novaclass-publico",
        "R2_BUCKET_PRIVADO": "novaclass-privado",
        "R2_URL_PUBLICA": "https://media.novaclass.test",
        "R2_ENDPOINT": "https://s3.amazonaws.com",
    }
    for nombre, valor in variables.items():
        monkeypatch.setenv(nombre, valor)
    obtener_configuracion.cache_clear()
    r2.cliente.cache_clear()
    with moto.mock_aws():
        import boto3

        creador = boto3.client("s3", region_name="us-east-1", aws_access_key_id="llave", aws_secret_access_key="secreto")
        for bucket in ("novaclass-publico", "novaclass-privado"):
            creador.create_bucket(Bucket=bucket)
        yield r2.cliente()
    obtener_configuracion.cache_clear()
    r2.cliente.cache_clear()


def test_r2_guardar_leer_firmar_y_borrar(modo_r2):
    r2.validar_configuracion()
    clave = servicio_almacenamiento.guardar(PDF, "lecciones/x", "pdf", privado=True, tipo_mime="application/pdf")
    assert servicio_almacenamiento.tamano(clave) == len(PDF)
    assert servicio_almacenamiento.leer_inicio(clave, cantidad=5) == b"%PDF-"
    url = servicio_almacenamiento.url_lectura_firmada(clave, "Guía ñ.pdf", "application/pdf")
    assert "novaclass-privado" in url and "X-Amz-Signature" in url and "response-content-disposition=inline" in url
    subida = servicio_almacenamiento.url_subida_firmada("lecciones/x/nuevo.pdf", "application/pdf", 10)
    assert "X-Amz-Signature" in subida
    servicio_almacenamiento.eliminar(clave, privado=True)
    assert servicio_almacenamiento.tamano(clave) is None

    foto = servicio_almacenamiento.guardar(b"webp", "perfiles/fotos", "webp", tipo_mime="image/webp")
    assert servicio_almacenamiento.url_publica(foto) == f"https://media.novaclass.test/{foto}"
    assert modo_r2.head_object(Bucket="novaclass-publico", Key=foto)["CacheControl"].startswith("public")


def test_r2_flujo_de_subida_directa(cliente, curso, modo_r2):
    subida = _pedir(cliente, curso).json()
    assert subida["url_subida"].startswith("https://") and "X-Amz-Signature" in subida["url_subida"]
    clave = subida["url_subida"].split("novaclass-privado/")[1].split("?")[0]
    # El navegador haría el PUT a R2; aquí se simula guardando el objeto directamente.
    modo_r2.put_object(Bucket="novaclass-privado", Key=clave, Body=PDF, ContentType="application/pdf")
    assert cliente.post(f"{curso['base']}/{subida['archivo_id']}/confirmar").status_code == 200
    ver = cliente.get(f"/v1/archivos-leccion/{subida['archivo_id']}/url").json()
    assert "X-Amz-Signature" in ver["url"] and ver["tipo_mime"] == "application/pdf"


def test_r2_incompleto_falla_al_arrancar(monkeypatch):
    monkeypatch.setenv("ALMACENAMIENTO", "r2")
    for nombre in ("R2_ACCOUNT_ID", "R2_ENDPOINT", "R2_BUCKET_PRIVADO"):
        monkeypatch.delenv(nombre, raising=False)
    obtener_configuracion.cache_clear()
    try:
        with pytest.raises(r2.R2SinConfigurar):
            r2.validar_configuracion()
    finally:
        obtener_configuracion.cache_clear()


def test_database_url_de_neon_usa_psycopg(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@ep-x.neon.tech/novaclass?sslmode=require")
    obtener_configuracion.cache_clear()
    try:
        configuracion = obtener_configuracion()
        assert configuracion.url_base_datos == "postgresql+psycopg://u:p@ep-x.neon.tech/novaclass?sslmode=require"
        assert configuracion.descripcion_base_datos == "novaclass@ep-x.neon.tech:5432"
    finally:
        obtener_configuracion.cache_clear()
