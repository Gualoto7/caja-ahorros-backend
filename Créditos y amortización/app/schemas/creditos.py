from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.tipos import EstadoCredito, EstadoCuota, ResultadoAprobacion
from app.schemas.comunes import Cedula, Dinero, Entrada, Monto, NumeroCuenta, Salida, Texto
from app.schemas.seguridad import UsuarioBreve


class SolicitudIn(Entrada):
    cedula: Cedula
    monto: Monto
    plazo_meses: int = Field(ge=1, examples=[12])
    destino: Texto = Field(max_length=200, examples=["Capital de trabajo"])


class ResolucionIn(Entrada):
    aprobar: bool
    observacion: Texto = Field(max_length=500, examples=["Capacidad de pago verificada"])


class EntregaIn(Entrada):
    forma: Literal["cuenta", "efectivo"]
    numero_cuenta: NumeroCuenta | None = Field(None, description="Obligatorio si la forma es «cuenta»")


class PagoIn(Entrada):
    monto: Monto = Field(description="Valor exacto que indica /creditos/{id}/proximo-pago")
    referencia: str = Field("", max_length=60)


class CuotaOut(Salida):
    numero: int
    fecha_vencimiento: date
    capital: Dinero
    interes: Dinero
    valor_cuota: Dinero
    saldo: Dinero
    estado: EstadoCuota


class AprobacionOut(Salida):
    resultado: ResultadoAprobacion
    observacion: str
    fecha_hora: datetime
    usuario: UsuarioBreve


class SocioBreve(Salida):
    cedula: str
    nombres: str
    apellidos: str


class CreditoOut(Salida):
    id: int
    socio: SocioBreve
    monto: Dinero
    plazo_meses: int
    destino: str
    tasa_anual: Dinero
    estado: EstadoCredito
    fecha_solicitud: date
    aprobacion: AprobacionOut | None


class CreditoDetalleOut(CreditoOut):
    cuotas: list[CuotaOut]


class ProximoPagoOut(BaseModel):
    numero_cuota: int
    fecha_vencimiento: date
    dias_mora: int
    valor_cuota: Dinero
    interes_mora: Dinero
    total: Dinero


class ReciboOut(BaseModel):
    recibo: str
    transaccion_id: int
    fecha_hora: datetime
    credito_id: int
    numero_cuota: int
    capital: Dinero
    interes: Dinero
    interes_mora: Dinero
    total: Dinero
    saldo_capital: Dinero
    estado_credito: EstadoCredito
    usuario: str


class ActualizacionOut(BaseModel):
    creditos_revisados: int
    creditos_modificados: int
