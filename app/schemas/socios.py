from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.tipos import Estado, Periodicidad, TipoCuenta, TipoMovimiento, TipoTransaccion
from app.schemas.comunes import Cedula, Correo, Dinero, Entrada, Monto, NumeroCuenta, Salida, Texto


class SocioEditar(Entrada):
    nombres: Texto = Field(max_length=80, examples=["María José"])
    apellidos: Texto = Field(max_length=80, examples=["Pérez Loor"])
    telefono: str = Field(pattern=r"^\+?[0-9]{7,14}$", examples=["0991234567"])
    fecha_nacimiento: date | None = None
    direccion: str | None = Field(None, max_length=200)
    correo: Correo | None = None
    ocupacion: str | None = Field(None, max_length=80)


class SocioIn(SocioEditar):
    cedula: Cedula
    fecha_ingreso: date | None = Field(None, description="Por defecto, la fecha de hoy")


class EstadoSocioIn(Entrada):
    activo: bool


class CuentaOut(Salida):
    numero: str
    tipo: TipoCuenta
    saldo: Dinero
    fecha_apertura: date
    estado: Estado


class SocioOut(Salida):
    id: int
    cedula: str
    nombres: str
    apellidos: str
    fecha_nacimiento: date | None
    direccion: str | None
    telefono: str
    correo: str | None
    ocupacion: str | None
    fecha_ingreso: date
    estado: Estado
    cuentas: list[CuentaOut]


class CuentaAhorroIn(Entrada):
    deposito_inicial: Monto
    referencia: str = Field("", max_length=60)


class OperacionAhorroIn(Entrada):
    numero_cuenta: NumeroCuenta
    monto: Monto
    referencia: str = Field("", max_length=60, description="Documento de referencia opcional")


class TipoAportacionIn(Entrada):
    nombre: Texto = Field(max_length=80, examples=["Aportación mensual"])
    monto: Monto
    periodicidad: Periodicidad
    obligatoria: bool = False


class TipoAportacionOut(Salida):
    id: int
    nombre: str
    monto: Dinero
    periodicidad: Periodicidad
    obligatoria: bool


class DepositoAportacionIn(Entrada):
    cedula: Cedula
    tipo_aportacion_id: int
    monto: Monto | None = Field(None, description="Por defecto, el monto definido en el tipo de aportación")
    referencia: str = Field("", max_length=60)


class RetiroAportacionIn(Entrada):
    cedula: Cedula
    monto: Monto
    referencia: str = Field("", max_length=60)


class ComprobanteOut(BaseModel):
    comprobante: str = Field(description="Número secuencial")
    transaccion_id: int
    fecha_hora: datetime
    tipo: TipoTransaccion
    cuenta: str
    monto: Dinero
    saldo_posterior: Dinero
    usuario: str


class MovimientoOut(Salida):
    fecha: datetime
    tipo: TipoMovimiento
    monto: Dinero
    saldo_posterior: Dinero


class ConsultaOut(BaseModel):
    """Respuesta del servicio web, tal como la define la SRS (sección 4.2)."""
    cedula: str
    cuenta: str
    saldo_actual: Dinero
    movimientos: list[MovimientoOut] = Field(description="Hasta 3, del más reciente al más antiguo")
