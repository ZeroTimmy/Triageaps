from sqlalchemy import create_engine

from .config import settings

url = settings.database_url.strip().strip('"').strip("'")
for prefijo in ("postgres://", "postgresql://"):
    if url.startswith(prefijo):
        url = "postgresql+psycopg://" + url[len(prefijo):]
        break

engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def get_conn():
    """Una conexión con transacción por petición. Si la ruta falla, se revierte."""
    with engine.begin() as conn:
        yield conn
