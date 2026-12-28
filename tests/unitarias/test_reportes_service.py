"""Reportes calculados con datos simulados."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock, create_autospec, patch

import pytest
from openpyxl import load_workbook

from app.core.errors import DatosInvalidos, NoEncontrado
from app.models import (
    AsientoContable, Credito, CuentaAhorro, CuentaAportaciones, CuentaContable, Cuota, DetalleAsiento, Movimiento,
    Socio, Transaccion,
)
from app.models.tipos import EstadoCredito, EstadoCuota, EstadoTransaccion, TipoMovimiento
from app.repositories.contabilidad import AsientoRepository
from app.repositories.creditos import CreditoRepository
from app.repositories.socios import CuentaRepository, MovimientoRepository, SocioRepository
from app.services import reportes
from app.services.reportes import ReporteService

HOY = date(2026, 12, 27)
CERO = Decimal("0.00")


@pytest.fixture
def servicio():
    s = ReporteService(Mock())
    s.asientos = create_autospec(AsientoRepository, instance=True)
    s.creditos = create_autospec(CreditoRepository, instance=True)
    s.socios = create_autospec(SocioRepository, instance=True)
    s.cuentas = create_autospec(CuentaRepository, instance=True)
    s.movimientos = create_autospec(MovimientoRepository, instance=True)
    with patch.object(reportes.reloj, "hoy", return_value=HOY):
        yield s


def asiento(id_, monto, nombre="Caja"):
    monto = Decimal(monto)
    return AsientoContable(
        id=id_, fecha=HOY, descripcion="Depósito",
        transaccion=Transaccion(id=id_, estado=EstadoTransaccion.CONTABILIZADA),
        detalles=[
            DetalleAsiento(cuenta_contable=CuentaContable(codigo="1.1.01", nombre=nombre), debe=monto, haber=CERO),
            DetalleAsiento(cuenta_contable=CuentaContable(codigo="2.1.01", nombre="Ahorros"), debe=CERO, haber=monto),
        ])


def test_libro_diario_suma_debe_y_haber(servicio):
    servicio.asientos.entre_fechas.return_value = [asiento(1, "100.10"), asiento(2, "50.25")]
    libro = servicio.libro_diario(HOY, HOY)
    servicio.asientos.entre_fechas.assert_called_once_with(HOY, HOY)
    assert libro.total_debe == libro.total_haber == Decimal("150.35")
    assert [a.comprobante for a in libro.asientos] == ["00000001", "00000002"]


def test_libro_diario_rechaza_rango_invertido(servicio):
    with pytest.raises(DatosInvalidos):
        servicio.libro_diario(date(2026, 12, 28), HOY)
    servicio.asientos.entre_fechas.assert_not_called()


def test_excel_trae_los_datos_y_no_ejecuta_formulas(servicio):
    servicio.asientos.entre_fechas.return_value = [asiento(1, "100.10", nombre="=1+1")]
    hoja = load_workbook(BytesIO(servicio.libro_diario_excel(HOY, HOY))).active
    filas = list(hoja.iter_rows(min_row=4))
    assert [c.value for c in filas[0]][1:] == ["00000001", "Depósito", "1.1.01", "=1+1", 100.1, 0]
    assert filas[0][4].data_type == "s"  # texto, no fórmula
    assert [c.value for c in filas[-1]][4:] == ["Total", 100.1, 100.1]


def test_pdf_acepta_simbolos_en_los_nombres(servicio):
    servicio.asientos.entre_fechas.return_value = [asiento(1, "10", nombre="<b>Caja & Bancos")]
    assert servicio.libro_diario_pdf(HOY, HOY).startswith(b"%PDF")


def test_pdf_tiene_encabezado_partidas_y_total(servicio):
    servicio.asientos.entre_fechas.return_value = [asiento(1, "1234.5")]
    with patch.object(reportes, "Table", wraps=reportes.Table) as tabla:
        servicio.libro_diario_pdf(HOY, HOY)
    filas = tabla.call_args_list[0].args[0]
    assert filas[0] == reportes.ENCABEZADOS
    assert [(f[1], f[3], f[5], f[6]) for f in filas[1:3]] == [
        ("00000001", "1.1.01", "1,234.50", "0.00"), ("00000001", "2.1.01", "0.00", "1,234.50")]
    assert filas[3][4:] == ["Total", "1,234.50", "1,234.50"]


def test_historial_rechaza_rango_invertido(servicio):
    with pytest.raises(DatosInvalidos):
        servicio.historial_ahorros("1710034065", "1000000001", HOY, date(2026, 12, 26))
    servicio.cuentas.ahorro.assert_not_called()


def test_historial_solo_si_la_cedula_es_la_del_titular(servicio):
    cuenta = CuentaAhorro(id=4, saldo=Decimal("70"), socio=Socio(cedula="1710034065", nombres="Ana", apellidos="Loor"))
    movimiento = Movimiento(
        tipo=TipoMovimiento.RETIRO, monto=Decimal("30"), saldo_posterior=Decimal("70"),
        transaccion=Transaccion(id=9, fecha_hora=datetime(2026, 12, 27, 8)))
    servicio.cuentas.ahorro.return_value = cuenta
    servicio.movimientos.historial.return_value = [movimiento]
    historial = servicio.historial_ahorros("1710034065", "1000000001", None, HOY)
    servicio.movimientos.historial.assert_called_once_with(4, None, HOY)
    assert (historial.socio, historial.saldo_actual) == ("Loor Ana", 70)
    fila = historial.movimientos[0]
    assert (fila.comprobante, fila.tipo, fila.monto, fila.saldo) == ("00000009", "Retiro", 30, 70)
    with pytest.raises(NoEncontrado):
        servicio.historial_ahorros("0926687856", "1000000001", None, None)
    servicio.cuentas.ahorro.return_value = None
    with pytest.raises(NoEncontrado):
        servicio.historial_ahorros("1710034065", "1000000009", None, None)


def credito(id_, estado, *cuotas):
    return Credito(
        id=id_, estado=estado, monto=Decimal(300), socio=Socio(cedula="1710034065", nombres="Ana", apellidos="Loor"),
        cuotas=[Cuota(numero=n, capital=Decimal(100), fecha_vencimiento=f, estado=e)
                for n, (f, e) in enumerate(cuotas, 1)])


def test_cartera_calcula_saldo_y_mora(servicio):
    P = EstadoCuota.PENDIENTE
    servicio.creditos.filtrar.return_value = [
        credito(1, EstadoCredito.EN_MORA, (date(2026, 10, 27), EstadoCuota.PAGADA), (date(2026, 12, 20), P),
                (date(2026, 12, 26), P), (HOY, P)),
        credito(2, EstadoCredito.APROBADO, (date(2026, 12, 1), P)),  # aún no se entrega: no debe nada
    ]
    cartera = servicio.cartera(None)
    assert [(c.saldo_capital, c.cuotas_vencidas, c.dias_mora) for c in cartera.creditos] == [(300, 2, 7), (0, 0, 0)]
    assert cartera.total_saldo_capital == 300


def test_resumen_de_aportaciones(servicio):
    socios = {1: Socio(cedula="1", nombres="Zoe", apellidos="Vera"), 2: Socio(cedula="2", nombres="Ana", apellidos="Loor")}
    totales = {TipoMovimiento.DEPOSITO: [(1, 2, Decimal(40)), (2, 1, Decimal(20))],
               TipoMovimiento.RETIRO: [(1, 1, Decimal(15))]}
    servicio.movimientos.aportaciones_por_socio.side_effect = totales.get
    servicio.movimientos.aportaciones_por_tipo.return_value = [("Mensual", 3, Decimal(60))]
    servicio.socios.obtener.side_effect = socios.get
    servicio.cuentas.aportaciones.side_effect = lambda i: CuentaAportaciones(saldo=Decimal({1: 25, 2: 20}[i]))
    resumen = servicio.resumen_aportaciones()
    assert [(s.socio, s.depositado, s.retirado, s.saldo) for s in resumen.por_socio] == [
        ("Loor Ana", 20, 0, 20), ("Vera Zoe", 40, 15, 25)]
    assert [(t.tipo, t.cantidad, t.total) for t in resumen.por_tipo] == [("Mensual", 3, 60)]
