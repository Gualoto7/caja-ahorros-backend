"""Cálculo del sistema francés y de la mora. Son funciones puras, fáciles de probar."""
import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.errors import ReglaIncumplida
from app.models.tipos import redondear

DIAS_ANIO = 360  # año comercial


@dataclass
class FilaAmortizacion:
    numero: int
    fecha_vencimiento: date
    capital: Decimal
    interes: Decimal
    valor_cuota: Decimal
    saldo: Decimal


def sumar_meses(fecha: date, meses: int) -> date:
    """Suma meses y, si el día no existe, usa el último del mes.

    >>> sumar_meses(date(2026, 1, 31), 1)
    datetime.date(2026, 2, 28)
    >>> sumar_meses(date(2026, 12, 15), 1)
    datetime.date(2027, 1, 15)
    """
    anio, mes = divmod(fecha.year * 12 + fecha.month - 1 + meses, 12)
    return date(anio, mes + 1, min(fecha.day, calendar.monthrange(anio, mes + 1)[1]))


def tabla_francesa(monto: Decimal, tasa_anual: Decimal, plazo: int, inicio: date) -> list[FilaAmortizacion]:
    """Cuota fija. La última cuota absorbe los centavos del redondeo para que
    la suma del capital sea exactamente el monto aprobado (RF-CRE-04)."""
    tasa = tasa_anual / 100 / 12
    cuota = redondear(monto * tasa / (1 - (1 + tasa) ** -plazo) if tasa else monto / plazo)
    saldo, filas = monto, []
    for numero in range(1, plazo + 1):
        interes = redondear(saldo * tasa)
        capital = saldo if numero == plazo else cuota - interes
        saldo -= capital
        if capital <= 0 or saldo < 0:
            raise ReglaIncumplida("El monto es demasiado pequeño para ese plazo", "plazo_meses")
        filas.append(FilaAmortizacion(
            numero, sumar_meses(inicio, numero), capital, interes, capital + interes, saldo
        ))
    return filas


def calcular_mora(capital: Decimal, tasa_anual: Decimal, vencimiento: date, hoy: date) -> tuple[int, Decimal]:
    """Días de atraso e interés de mora sobre el capital vencido (RF-CRE-06).

    >>> calcular_mora(Decimal(1000), Decimal(18), date(2026, 1, 1), date(2026, 1, 31))
    (30, Decimal('15.00'))
    """
    dias = max((hoy - vencimiento).days, 0)
    return dias, redondear(capital * tasa_anual / 100 * dias / DIAS_ANIO)
