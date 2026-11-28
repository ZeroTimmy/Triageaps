from pydantic import BaseModel, ConfigDict, Field, field_validator

from .rules import formato_rut, rut_valido


class Base(BaseModel):
    # extra="forbid": rechaza campos no previstos (por ejemplo, intentar fijar la categoría)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(Base):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class IngresoIn(Base):
    nombre: str = Field(min_length=3, max_length=80)
    rut: str = Field(min_length=7, max_length=12)
    motivo: str = Field(min_length=3, max_length=200)

    @field_validator("nombre")
    @classmethod
    def _nombre(cls, v: str) -> str:
        if not all(c.isalpha() or c in " .'’-" for c in v):
            raise ValueError("caracteres no permitidos")
        return " ".join(v.split())

    @field_validator("rut")
    @classmethod
    def _rut(cls, v: str) -> str:
        if not rut_valido(v):
            raise ValueError("RUT inválido")
        return formato_rut(v)

    @field_validator("motivo")
    @classmethod
    def _motivo(cls, v: str) -> str:
        return "".join(c for c in v if c.isprintable() or c == "\n")


class TriageIn(Base):
    fc: int = Field(ge=20, le=250)
    pas: int = Field(ge=40, le=260)
    spo2: int = Field(ge=50, le=100)
    temperatura: float = Field(ge=30, le=43)
    categoria_final: int = Field(ge=1, le=5)
