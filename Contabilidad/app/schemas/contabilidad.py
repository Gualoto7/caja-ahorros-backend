from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.tipos import EstadoCredito, EstadoTransaccion, TipoCuentaContable, TipoTransaccion
from app.schemas.comunes import Dinero, Entrada, Salida, Texto
from app.schemas.seguridad import UsuarioBreve


class CuentaContableEditar(Entrada):
    nombre: Texto = Field(max_length=120, examples=["Bancos"])
    acepta_movimientos: bool
    activa: bool = True


class CuentaContableIn(Entrada):
    codigo: str = Field(pattern=r"^[0-9]+(\.[0-9]+)*$", max_length=20, examples=["1.1.02"])
    nombre: Texto = Field(max_length=120, examples=["Bancos"])
    tipo: TipoCuentaContable
    acepta_movimientos: bool
    padre_id: int | None = None


class CuentaContableOut(Salida):
    id: int
    codigo: str
    nombre: str
    tipo: TipoCuentaContable
    acepta_movimientos: bool
    activa: bool
    padre_id: int | None


class DetalleOut(BaseModel):
    codigo: str
    cuenta: str
    debe: Dinero
    haber: Dinero


class AsientoOut(BaseModel):
    id: int
    fecha: date
    descripcion: str
    comprobante: str
    estado: EstadoTransaccion
    detalles: list[DetalleOut]


class TransaccionOut(Salida):
    id: int
    comprobante: str
    fecha_hora: datetime
    tipo: TipoTransaccion
    monto: Dinero
    referencia: str
    estado: EstadoTransaccion
    usuario: UsuarioBreve


class TransaccionDetalleOut(TransaccionOut):
    asiento: AsientoOut


class AnulacionIn(Entrada):
    motivo: Texto = Field(max_length=80, examples=["Monto digitado por error"])


class LibroDiarioOut(BaseModel):
    desde: date
    hasta: date
    asientos: list[AsientoOut]
    total_debe: Dinero
    total_haber: Dinero


class HistorialItem(BaseModel):
    fecha: datetime
    comprobante: str
    tipo: str
    monto: Dinero
    saldo: Dinero


class HistorialOut(BaseModel):
    cedula: str
    socio: str
    cuenta: str
    saldo_actual: Dinero
    movimientos: list[HistorialItem]


class CarteraItem(BaseModel):
    credito_id: int
    cedula: str
    socio: str
    monto: Dinero
    estado: EstadoCredito
    saldo_capital: Dinero
    cuotas_vencidas: int
    dias_mora: int


class CarteraOut(BaseModel):
    creditos: list[CarteraItem]
    total_saldo_capital: Dinero


class AportacionTipoItem(BaseModel):
    tipo: str
    cantidad: int
    total: Dinero


class AportacionSocioItem(BaseModel):
    cedula: str
    socio: str
    depositado: Dinero
    retirado: Dinero
    saldo: Dinero


class ResumenAportacionesOut(BaseModel):
    por_tipo: list[AportacionTipoItem]
    por_socio: list[AportacionSocioItem]
