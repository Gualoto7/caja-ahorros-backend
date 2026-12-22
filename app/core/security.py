"""Hash de contraseñas y tokens (RNF-03, RNF-04)."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core import config
from app.core.errors import NoAutenticado

ALGORITMO = "HS256"
AMBITO_SISTEMA = "sistema"    # personal de la caja
AMBITO_CONSULTA = "consulta"  # aplicaciones externas, solo lectura (AD-04)


def cifrar_clave(clave: str) -> str:
    return bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode()


def verificar_clave(clave: str, clave_hash: str) -> bool:
    datos = clave.encode()
    return len(datos) <= 72 and bcrypt.checkpw(datos, clave_hash.encode())


def crear_token(sujeto: str, ambito: str, duracion: timedelta) -> str:
    vence = datetime.now(timezone.utc) + duracion
    return jwt.encode({"sub": sujeto, "ambito": ambito, "exp": vence}, config.SECRET_KEY, ALGORITMO)


def leer_token(token: str | None, ambito: str) -> str:
    """Devuelve el sujeto del token o lanza un error 401."""
    if not token:
        raise NoAutenticado("Falta el token de autenticación")
    try:
        datos = jwt.decode(token, config.SECRET_KEY, [ALGORITMO], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise NoAutenticado("El token no es válido o ya venció") from None
    if datos.get("ambito") != ambito:
        raise NoAutenticado("El token no sirve para este servicio")
    return datos["sub"]
