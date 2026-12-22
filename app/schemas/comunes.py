"""Estructura común de respuesta (ResponseRest y ErrorRest, figura 1 de la tarea)."""
from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints

from app.core.validadores import cedula_valida

T = TypeVar("T")


def _validar_cedula(valor: str) -> str:
    if not cedula_valida(valor):
        raise ValueError("La cédula debe tener 10 dígitos y ser válida")
    return valor


Cedula = Annotated[str, AfterValidator(_validar_cedula), Field(examples=["1710034065"])]
NumeroCuenta = Annotated[str, Field(pattern=r"^[0-9]{10}$", examples=["1000000001"])]
Correo = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120, examples=["ana@correo.com"])]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Monto = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2, examples=[50.00])]
Dinero = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorRest(BaseModel):
    codigo: int
    mensaje: str
    campo: str | None = None


class ResponseRest(BaseModel, Generic[T]):
    data: list[T]
    errors: list[ErrorRest] = []


class RespuestaError(BaseModel):
    data: list = []
    errors: list[ErrorRest]
