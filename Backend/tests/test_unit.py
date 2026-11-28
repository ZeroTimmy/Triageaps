import jwt
import pytest
from pydantic import ValidationError

from app import security
from app.rules import formato_rut, rut_valido, sugerir
from app.schemas import IngresoIn, TriageIn


def test_rut():
    assert rut_valido("12.345.678-5")
    assert not rut_valido("12.345.678-4")
    assert formato_rut("12.345.678-5") == "12345678-5"


@pytest.mark.parametrize(
    "fc,pas,spo2,t,esperada",
    [(80, 120, 98, 36.8, 5), (105, 120, 97, 37.0, 4), (125, 120, 97, 37.0, 3), (100, 110, 88, 37.0, 2), (100, 65, 98, 37.0, 1)],
)
def test_sugerir(fc, pas, spo2, t, esperada):
    assert sugerir(fc, pas, spo2, t) == esperada


def test_ingreso_normaliza():
    d = IngresoIn(nombre="  María   Pérez ", rut="12.345.678-5", motivo="Dolor de cabeza")
    assert d.nombre == "María Pérez" and d.rut == "12345678-5"


def test_ingreso_rechaza_datos_malos():
    with pytest.raises(ValidationError):
        IngresoIn(nombre="Ana<script>", rut="12.345.678-5", motivo="Dolor")
    with pytest.raises(ValidationError):
        IngresoIn(nombre="Ana Pérez", rut="12.345.678-0", motivo="Dolor")


def test_triage_rechaza_fuera_de_rango_y_campos_extra():
    ok = dict(fc=80, pas=120, spo2=98, temperatura=36.8, categoria_final=5)
    TriageIn(**ok)
    with pytest.raises(ValidationError):
        TriageIn(**{**ok, "spo2": 130})
    with pytest.raises(ValidationError):
        TriageIn(**{**ok, "rol": "admin"})


def test_hash_y_token():
    h = security.hash_password("clave-segura-123")
    assert security.verify_password(h, "clave-segura-123")
    assert not security.verify_password(h, "otra")
    assert not security.verify_password("!", "lo-que-sea")
    t = security.make_token(7, "medico")
    assert security.decode_token(t)["sub"] == "7"
    with pytest.raises(jwt.PyJWTError):
        security.decode_token(t + "x")
