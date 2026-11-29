import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import security as sec
from .config import settings
from .db import engine, get_conn
from .rules import sugerir
from .schemas import IngresoIn, LoginIn, TriageIn

log = logging.getLogger("triage")
prod = settings.env == "production"

app = FastAPI(
    title="API de triage y turnos APS",
    docs_url=None if prod else "/docs",
    redoc_url=None,
    openapi_url=None if prod else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def cabeceras(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if prod:
        resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return resp


@app.exception_handler(RequestValidationError)
async def datos_invalidos(request: Request, exc: RequestValidationError):
    # No se devuelven los valores recibidos, solo los nombres de los campos con error
    campos = ", ".join(sorted({str(e["loc"][-1]) for e in exc.errors()}))
    return JSONResponse({"detail": f"Datos inválidos en: {campos}"}, status_code=422)


@app.exception_handler(Exception)
async def error_interno(request: Request, exc: Exception):
    log.exception("Error no controlado")  # el detalle queda solo en el registro del servidor
    return JSONResponse({"detail": "Error interno del servidor"}, status_code=500)


# ---------- utilidades ----------
def client_ip(request: Request) -> str:
    # Con TRUST_PROXY=true se usa la IP que informa el proxy (Render). Úsalo solo detrás de uno.
    if settings.trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()[:45]
    return (request.client.host if request.client else "")[:45]


def audit(conn, accion, request, codigo=None, user=None, username=None, rol=None):
    conn.execute(
        text(
            "INSERT INTO auditoria (usuario_id, username, rol, accion, codigo_turno, ip) "
            "VALUES (:u, :n, :r, :a, :c, :ip)"
        ),
        {
            "u": user["id"] if user else None,
            "n": user["username"] if user else username,
            "r": user["rol"] if user else rol,
            "a": accion,
            "c": codigo,
            "ip": client_ip(request),
        },
    )


FULL = """
SELECT a.id, a.codigo_turno, p.nombre, a.estado, a.motivo, a.categoria, a.llegada_en AS llegada,
       e.fc, e.pas, e.spo2, e.temperatura
FROM atenciones a
JOIN pacientes p ON p.id = a.paciente_id
LEFT JOIN evaluaciones_triage e ON e.atencion_id = a.id
"""


def to_full(r) -> dict:
    v = None if r["fc"] is None else {
        "fc": r["fc"], "pas": r["pas"], "spo2": r["spo2"], "temperatura": float(r["temperatura"])
    }
    return {
        "id": r["id"], "codigo_turno": r["codigo_turno"], "nombre": r["nombre"], "estado": r["estado"],
        "motivo": r["motivo"], "categoria": r["categoria"], "llegada": r["llegada"], "vitales": v,
    }


def crear_atencion(conn, d: IngresoIn, creado_por: int) -> dict:
    # Si el RUT ya existe se conserva el nombre guardado: nadie puede cambiarlo desde el ingreso
    p = conn.execute(
        text(
            "INSERT INTO pacientes (rut, nombre) VALUES (:r, :n) "
            "ON CONFLICT (rut) DO UPDATE SET rut = EXCLUDED.rut RETURNING id, nombre"
        ),
        {"r": d.rut, "n": d.nombre},
    ).mappings().first()
    a = conn.execute(
        text(
            "INSERT INTO atenciones (paciente_id, motivo, creado_por) VALUES (:p, :m, :c) "
            "RETURNING id, codigo_turno, estado"
        ),
        {"p": p["id"], "m": d.motivo, "c": creado_por},
    ).mappings().first()
    return {"id": a["id"], "codigo_turno": a["codigo_turno"], "nombre": p["nombre"], "estado": a["estado"]}


# ---------- rutas ----------
@app.get("/api/salud")
def salud():
    return {"estado": "ok"}


@app.post("/api/auth/login")
def login(d: LoginIn, request: Request):
    sec.limit(f"login:{client_ip(request)}", 10, 300)
    # Transacción propia: el intento fallido debe quedar registrado aunque se responda 401
    with engine.begin() as conn:
        u = conn.execute(
            text("SELECT id, username, nombre, rol, password_hash, activo FROM usuarios WHERE username = :u"),
            {"u": d.username},
        ).mappings().first()
        ok = sec.verify_password(u["password_hash"] if u else sec.DUMMY_HASH, d.password) and bool(u) and u["activo"]
        audit(conn, "Inicio de sesión" if ok else "Intento de inicio de sesión fallido", request,
              user=dict(u) if ok else None, username=d.username)
    if not ok:
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    return {"access_token": sec.make_token(u["id"], u["rol"]), "rol": u["rol"], "nombre": u["nombre"]}


@app.post("/api/publico/ingreso")
def ingreso_publico(d: IngresoIn, request: Request, conn=Depends(get_conn)):
    sec.limit(f"ingreso:{client_ip(request)}", 20, 600)
    t = conn.execute(text("SELECT id FROM usuarios WHERE username = 'totem'")).first()
    if not t:
        raise HTTPException(503, "Servicio no disponible")
    r = crear_atencion(conn, d, t[0])
    audit(conn, "Ingreso autónomo", request, codigo=r["codigo_turno"], rol="publico")
    return r


@app.get("/api/pantalla")
def pantalla(request: Request, conn=Depends(get_conn)):
    """Ruta pública: solo códigos de turno, nunca nombres ni datos clínicos."""
    sec.limit(f"pantalla:{client_ip(request)}", 120, 60)
    llamados = conn.execute(
        text("SELECT codigo_turno FROM atenciones WHERE estado IN ('llamado', 'en_box') ORDER BY llamado_en")
    ).all()
    cola = conn.execute(
        text("SELECT codigo_turno FROM atenciones WHERE estado = 'en_cola' ORDER BY categoria, llegada_en LIMIT 6")
    ).all()
    pend = conn.execute(text("SELECT count(*) FROM atenciones WHERE estado = 'esperando_triage'")).scalar()
    return {
        "llamados": [{"codigo_turno": r[0], "box": "Box 1"} for r in llamados],
        "proximos": [{"codigo_turno": r[0], "espera_min": 5 + i * 8} for i, r in enumerate(cola)],
        "pendientes": pend,
    }


# --- Recepción ---
@app.post("/api/atenciones")
def nueva_atencion(d: IngresoIn, request: Request, user=Depends(sec.require("recepcion")), conn=Depends(get_conn)):
    r = crear_atencion(conn, d, user["id"])
    audit(conn, "Ingreso de paciente", request, codigo=r["codigo_turno"], user=user)
    return r


@app.get("/api/atenciones")
def listar_atenciones(user=Depends(sec.require("recepcion")), conn=Depends(get_conn)):
    # Recepción no ve el motivo ni los signos vitales
    rows = conn.execute(
        text(
            "SELECT a.id, a.codigo_turno, p.nombre, a.estado FROM atenciones a "
            "JOIN pacientes p ON p.id = a.paciente_id ORDER BY a.llegada_en DESC LIMIT 200"
        )
    ).mappings().all()
    return [dict(r) for r in rows]


# --- Enfermería de triage ---
@app.get("/api/triage/pendientes")
def pendientes(user=Depends(sec.require("triage")), conn=Depends(get_conn)):
    rows = conn.execute(
        text(
            "SELECT a.id, a.codigo_turno, p.nombre, p.rut, a.motivo, a.llegada_en AS llegada "
            "FROM atenciones a JOIN pacientes p ON p.id = a.paciente_id "
            "WHERE a.estado = 'esperando_triage' ORDER BY a.llegada_en"
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/triage/{aid}")
def evaluar(aid: int, d: TriageIn, request: Request, user=Depends(sec.require("triage")), conn=Depends(get_conn)):
    a = conn.execute(
        text("SELECT id, codigo_turno FROM atenciones WHERE id = :i AND estado = 'esperando_triage' FOR UPDATE"),
        {"i": aid},
    ).mappings().first()
    if not a:
        raise HTTPException(404, "Atención no encontrada o ya evaluada")
    temp = round(d.temperatura, 1)
    sugerida = sugerir(d.fc, d.pas, d.spo2, temp)  # la sugerencia la calcula el servidor, no el cliente
    conn.execute(
        text(
            "INSERT INTO evaluaciones_triage (atencion_id, fc, pas, spo2, temperatura, categoria_sugerida, "
            "categoria_final, enfermero_id) VALUES (:a, :fc, :pas, :spo2, :t, :s, :f, :e)"
        ),
        {"a": aid, "fc": d.fc, "pas": d.pas, "spo2": d.spo2, "t": temp, "s": sugerida,
         "f": d.categoria_final, "e": user["id"]},
    )
    conn.execute(
        text("UPDATE atenciones SET estado = 'en_cola', categoria = :c WHERE id = :i"),
        {"c": d.categoria_final, "i": aid},
    )
    audit(conn, f"Categorización C{d.categoria_final}", request, codigo=a["codigo_turno"], user=user)
    return {"id": aid, "codigo_turno": a["codigo_turno"], "estado": "en_cola"}


# --- Médico de box ---
@app.get("/api/cola")
def cola(user=Depends(sec.require("medico")), conn=Depends(get_conn)):
    actual = conn.execute(text(FULL + "WHERE a.estado IN ('llamado', 'en_box') LIMIT 1")).mappings().first()
    rows = conn.execute(
        text(FULL + "WHERE a.estado = 'en_cola' ORDER BY a.categoria, a.llegada_en")
    ).mappings().all()
    return {"actual": to_full(actual) if actual else None, "cola": [to_full(r) for r in rows]}


@app.post("/api/medico/llamar")
def llamar(request: Request, user=Depends(sec.require("medico")), conn=Depends(get_conn)):
    conn.execute(text("SELECT pg_advisory_xact_lock(42)"))  # evita dos llamados simultáneos
    if conn.execute(text("SELECT 1 FROM atenciones WHERE estado IN ('llamado', 'en_box') LIMIT 1")).first():
        raise HTTPException(409, "Finaliza la atención actual antes de llamar al siguiente")
    sig = conn.execute(
        text("SELECT id FROM atenciones WHERE estado = 'en_cola' ORDER BY categoria, llegada_en LIMIT 1 FOR UPDATE")
    ).first()
    if not sig:
        raise HTTPException(404, "No hay pacientes en cola")
    codigo = conn.execute(
        text("UPDATE atenciones SET estado = 'llamado', llamado_en = now() WHERE id = :i RETURNING codigo_turno"),
        {"i": sig[0]},
    ).scalar()
    audit(conn, "Llamado a Box 1", request, codigo=codigo, user=user)
    return to_full(conn.execute(text(FULL + "WHERE a.id = :i"), {"i": sig[0]}).mappings().first())


def _estado_actual(conn, aid: int, esperado: str) -> None:
    e = conn.execute(text("SELECT estado FROM atenciones WHERE id = :i FOR UPDATE"), {"i": aid}).scalar()
    if e is None:
        raise HTTPException(404, "Atención no encontrada")
    if e != esperado:
        raise HTTPException(409, "La atención no está en el estado esperado")


@app.post("/api/medico/{aid}/ingreso-box")
def ingreso_box(aid: int, request: Request, user=Depends(sec.require("medico")), conn=Depends(get_conn)):
    _estado_actual(conn, aid, "llamado")
    codigo = conn.execute(
        text("UPDATE atenciones SET estado = 'en_box', ingreso_box_en = now() WHERE id = :i RETURNING codigo_turno"),
        {"i": aid},
    ).scalar()
    audit(conn, "Ingreso a box", request, codigo=codigo, user=user)
    return to_full(conn.execute(text(FULL + "WHERE a.id = :i"), {"i": aid}).mappings().first())


@app.post("/api/medico/{aid}/finalizar")
def finalizar(aid: int, request: Request, user=Depends(sec.require("medico")), conn=Depends(get_conn)):
    _estado_actual(conn, aid, "en_box")
    codigo = conn.execute(
        text("UPDATE atenciones SET estado = 'atendido', fin_en = now() WHERE id = :i RETURNING codigo_turno"),
        {"i": aid},
    ).scalar()
    audit(conn, "Atención finalizada", request, codigo=codigo, user=user)
    return to_full(conn.execute(text(FULL + "WHERE a.id = :i"), {"i": aid}).mappings().first())


# --- Administrador ---
@app.get("/api/auditoria")
def auditoria(user=Depends(sec.require("admin")), conn=Depends(get_conn)):
    rows = conn.execute(
        text("SELECT fecha, username, rol, accion, codigo_turno FROM auditoria ORDER BY id DESC LIMIT 50")
    ).mappings().all()
    return [dict(r) for r in rows]
