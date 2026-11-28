"""Reglas puras (sin base de datos): RUT y categoría sugerida de triage."""
import re


def normalizar_rut(r: str) -> str:
    return r.replace(".", "").replace(" ", "").replace("-", "").upper()


def dv(cuerpo: str) -> str:
    s, m = 0, 2
    for ch in reversed(cuerpo):
        s += int(ch) * m
        m = 2 if m == 7 else m + 1
    r = 11 - s % 11
    return "0" if r == 11 else "K" if r == 10 else str(r)


def rut_valido(r: str) -> bool:
    r = normalizar_rut(r)
    return bool(re.fullmatch(r"\d{7,8}[\dK]", r)) and dv(r[:-1]) == r[-1]


def formato_rut(r: str) -> str:
    r = normalizar_rut(r)
    return r[:-1] + "-" + r[-1]


def sugerir(fc: int, pas: int, spo2: int, temperatura: float) -> int:
    """Categoría C1 a C5 propuesta según signos vitales. Enfermería la valida o cambia."""
    if spo2 < 85 or pas < 70:
        return 1
    if spo2 < 90 or fc > 150 or fc < 40 or pas < 80:
        return 2
    if spo2 < 94 or fc > 120 or temperatura >= 39.5 or pas < 90:
        return 3
    if temperatura >= 38 or fc > 100:
        return 4
    return 5
