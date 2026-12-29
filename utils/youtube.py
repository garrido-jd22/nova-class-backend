"""Validación de enlaces de YouTube. Por ahora es el único proveedor de video (luego S3)."""

import re
from urllib.parse import parse_qs, urlparse

PATRON_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
DOMINIOS_YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com"}


def extraer_id_youtube(url: str | None) -> str | None:
    """Devuelve el id de 11 caracteres de un enlace de YouTube, o `None` si no lo es.

    Admite: youtube.com/watch?v=ID, youtu.be/ID, youtube.com/embed/ID, /shorts/ID y /live/ID.
    """
    if not url:
        return None
    partes = urlparse(url.strip())
    if partes.scheme not in {"http", "https"}:
        return None
    dominio = (partes.hostname or "").lower()
    candidato: str | None = None
    if dominio in {"youtu.be", "www.youtu.be"}:
        candidato = partes.path.lstrip("/").split("/")[0]
    elif dominio in DOMINIOS_YOUTUBE:
        if partes.path == "/watch":
            candidato = (parse_qs(partes.query).get("v") or [None])[0]
        else:
            segmentos = [s for s in partes.path.split("/") if s]
            if len(segmentos) >= 2 and segmentos[0] in {"embed", "shorts", "live", "v"}:
                candidato = segmentos[1]
    return candidato if candidato and PATRON_ID.match(candidato) else None
