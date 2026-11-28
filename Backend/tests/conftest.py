import os

# Valores falsos para que las pruebas unitarias no necesiten base de datos
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/prueba")
os.environ.setdefault("JWT_SECRET", "x" * 40)
