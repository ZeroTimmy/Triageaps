import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text

from .config import settings
from .db import get_conn

_ph = PasswordHasher()
# Hash falso para gastar el mismo tiempo cuando el usuario no existe (evita enumerar usuarios)
DUMMY_HASH = _ph.hash("contrasena-de-relleno")


def hash_password(p: str) -> str:
    return _ph.hash(p)


def verify_password(h: str, p: str) -> bool:
    try:
        return _ph.verify(h, p)
    except Exception:
        return False


def make_token(user_id: int, rol: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_minutes)
    return jwt.encode({"sub": str(user_id), "rol": rol, "exp": exp}, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})


_bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer), conn=Depends(get_conn)) -> dict:
    if not creds:
        raise HTTPException(401, "No autenticado")
    try:
        uid = int(decode_token(creds.credentials)["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Sesión inválida o vencida")
    # El rol y el estado de la cuenta se leen de la base en cada petición, no del token
    u = conn.execute(
        text("SELECT id, username, nombre, rol, activo FROM usuarios WHERE id = :i"), {"i": uid}
    ).mappings().first()
    if not u or not u["activo"]:
        raise HTTPException(401, "Sesión inválida o vencida")
    return dict(u)


def require(*roles: str):
    def dep(user: dict = Depends(current_user)) -> dict:
        if user["rol"] not in roles:
            raise HTTPException(403, "Acción no permitida para este rol")
        return user

    return dep


# Límite de peticiones por clave (IP), en memoria. Suficiente para una sola instancia.
_hits: dict[str, deque] = defaultdict(deque)


def limit(clave: str, maximo: int, ventana: int) -> None:
    ahora = time.monotonic()
    d = _hits[clave]
    while d and ahora - d[0] > ventana:
        d.popleft()
    if len(d) >= maximo:
        raise HTTPException(429, "Demasiadas solicitudes. Intenta de nuevo más tarde.")
    d.append(ahora)
