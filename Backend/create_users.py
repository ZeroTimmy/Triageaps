"""Crea el usuario técnico del tótem y, si quieres, usuarios de prueba o uno nuevo.
Uso (con el entorno virtual activo, dentro de la carpeta backend):  python create_users.py
"""
import getpass

from sqlalchemy import text

from app.db import engine
from app.security import hash_password

ROLES = {"recepcion": "Recepción", "triage": "Enfermería", "medico": "Médico", "admin": "Administrador"}


def pedir_clave() -> str:
    while True:
        c = getpass.getpass("Contraseña (mínimo 8 caracteres): ")
        if len(c) >= 8:
            return c
        print("Muy corta, intenta de nuevo.")


def crear(conn, username, nombre, rol, clave):
    conn.execute(
        text(
            "INSERT INTO usuarios (username, nombre, password_hash, rol) VALUES (:u, :n, :h, :r) "
            "ON CONFLICT (username) DO NOTHING"
        ),
        {"u": username, "n": nombre, "h": hash_password(clave), "r": rol},
    )


def main():
    with engine.begin() as conn:
        # Cuenta técnica para los ingresos del tótem: desactivada y sin contraseña usable
        conn.execute(
            text(
                "INSERT INTO usuarios (username, nombre, password_hash, rol, activo) "
                "VALUES ('totem', 'Tótem de ingreso', '!', 'recepcion', FALSE) ON CONFLICT (username) DO NOTHING"
            )
        )
    print("Usuario técnico del tótem listo.")
    op = input("1) Crear 4 usuarios de prueba  2) Crear un usuario  Enter) Salir: ").strip()
    if op == "1":
        clave = pedir_clave()
        with engine.begin() as conn:
            for rol, nombre in ROLES.items():
                crear(conn, rol, nombre, rol, clave)
        print("Listo: usuarios recepcion, triage, medico y admin con la contraseña que elegiste.")
    elif op == "2":
        u = input("Nombre de usuario: ").strip()
        n = input("Nombre completo: ").strip()
        r = input(f"Rol {list(ROLES)}: ").strip()
        if r not in ROLES or not u or not n:
            print("Datos inválidos.")
            return
        with engine.begin() as conn:
            crear(conn, u, n, r, pedir_clave())
        print("Usuario creado.")


if __name__ == "__main__":
    main()
