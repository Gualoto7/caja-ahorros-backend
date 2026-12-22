"""Tipos y enumeraciones que comparten los modelos."""
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from sqlalchemy import Enum, Numeric

CENTAVO = Decimal("0.01")


def redondear(valor) -> Decimal:
    return Decimal(valor).quantize(CENTAVO, ROUND_HALF_UP)


def dinero():
    return Numeric(12, 2)


def texto_enum(clase):
    """Guarda el valor del enum como texto legible."""
    return Enum(clase, native_enum=False, length=30, values_callable=lambda e: [m.value for m in e])


class Modulo(StrEnum):
    CONFIGURACION = "configuracion"
    SOCIOS = "socios"
    APORTACIONES = "aportaciones"
    CREDITOS = "creditos"
    CONTABILIDAD = "contabilidad"
    REPORTES = "reportes"


class Operacion(StrEnum):
    CONSULTAR = "consultar"
    CREAR = "crear"
    EDITAR = "editar"
    ANULAR = "anular"


class EstadoUsuario(StrEnum):
    ACTIVO = "Activo"
    INACTIVO = "Inactivo"
    BLOQUEADO = "Bloqueado"


class Estado(StrEnum):
    ACTIVO = "Activo"
    INACTIVO = "Inactivo"


class TipoCuenta(StrEnum):
    AHORRO = "ahorro"
    APORTACIONES = "aportaciones"


class Periodicidad(StrEnum):
    MENSUAL = "mensual"
    ANUAL = "anual"
    UNICA = "única"


class TipoMovimiento(StrEnum):
    DEPOSITO = "Depósito"
    RETIRO = "Retiro"
    CREDITO = "Acreditación de crédito"
    REVERSO_INGRESO = "Reverso de ingreso"  # resta al saldo
    REVERSO_EGRESO = "Reverso de egreso"    # suma al saldo


class EstadoCredito(StrEnum):
    SOLICITADO = "Solicitado"
    RECHAZADO = "Rechazado"
    APROBADO = "Aprobado"
    VIGENTE = "Vigente"
    EN_MORA = "EnMora"
    CANCELADO = "Cancelado"


class EstadoCuota(StrEnum):
    PENDIENTE = "Pendiente"
    VENCIDA = "Vencida"
    PAGADA = "Pagada"


class ResultadoAprobacion(StrEnum):
    APROBADO = "Aprobado"
    RECHAZADO = "Rechazado"
    RECHAZO_AUTOMATICO = "Rechazo automático"


class TipoTransaccion(StrEnum):
    DEPOSITO_AHORRO = "Depósito de ahorros"
    RETIRO_AHORRO = "Retiro de ahorros"
    DEPOSITO_APORTACION = "Depósito de aportación"
    RETIRO_APORTACION = "Retiro de aportación"
    ENTREGA_CUENTA = "Entrega de crédito a cuenta"
    ENTREGA_EFECTIVO = "Entrega de crédito en efectivo"
    PAGO_CUOTA = "Pago de cuota"
    REVERSO = "Reverso"


class EstadoTransaccion(StrEnum):
    EN_PROCESO = "EnProceso"
    CONTABILIZADA = "Contabilizada"
    ANULADA = "Anulada"


class TipoCuentaContable(StrEnum):
    ACTIVO = "activo"
    PASIVO = "pasivo"
    PATRIMONIO = "patrimonio"
    INGRESO = "ingreso"
    GASTO = "gasto"
