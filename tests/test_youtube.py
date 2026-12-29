"""Pruebas de la validación de enlaces de YouTube."""

import pytest

from utils.youtube import extraer_id_youtube


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtube.com/watch?v=dQw4w9WgXcQ&t=30s",
        "https://youtu.be/dQw4w9WgXcQ?si=abc",
        "https://www.youtube.com/embed/dQw4w9WgXcQ",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
    ],
)
def test_enlaces_validos(url):
    assert extraer_id_youtube(url) == "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    ["https://vimeo.com/123", "javascript:alert(1)", "https://youtube.com/watch?v=corto", "texto", "", None],
)
def test_enlaces_invalidos(url):
    assert extraer_id_youtube(url) is None
