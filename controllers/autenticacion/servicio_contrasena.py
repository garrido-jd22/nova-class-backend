"""Hash y verificación de contraseñas con Argon2."""

from pwdlib import PasswordHash

_hasher = PasswordHash.recommended()

# Se verifica contra este hash cuando el correo no existe, para que la respuesta
# tarde lo mismo y no revele qué correos están registrados.
HASH_FICTICIO = _hasher.hash("contrasena-ficticia-novaclass")


def generar_hash(contrasena: str) -> str:
    return _hasher.hash(contrasena)


def verificar_contrasena(contrasena: str, contrasena_hash: str) -> bool:
    return _hasher.verify(contrasena, contrasena_hash)
