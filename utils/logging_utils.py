"""Configuración de logs en la terminal con un formato uniforme."""

import logging


def configurar_logging() -> logging.Logger:
    """Configura el logger raíz de la aplicación una sola vez."""
    logger = logging.getLogger("novaclass")
    if not logger.handlers:
        manejador = logging.StreamHandler()
        manejador.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        logger.addHandler(manejador)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
