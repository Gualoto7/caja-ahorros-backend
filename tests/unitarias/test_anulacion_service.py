"""Anulación con asiento de reverso."""
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, create_autospec, patch

import pytest

from app.core.errors import ReglaIncumplida, SinPermiso
from app.models import (
    AsientoContable, Credito, CuentaAhorro, CuentaContable, Cuota, DetalleAsiento, Movimiento, PagoCuota, Perfil,
    Transaccion, Usuario,
)
from app.models.tipos import EstadoCredito, EstadoCuota, EstadoTransaccion, TipoMovimiento, TipoTransaccion
from app.repositories.creditos import CreditoRepository, PagoCuotaRepository
from app.repositories.socios import MovimientoRepository
from app.services import anulacion
from app.services.ahorros import AhorroService
from app.services.anulacion import AnulacionService
from app.services.contabilidad import ContabilidadService

CERO, TREINTA = Decimal("0.00"), Decimal("30.00")
CONTADOR = Usuario(id=1, perfil=Perfil(nombre="Contador"))


def transaccion(tipo=TipoTransaccion.RETIRO_AHORRO, estado=EstadoTransaccion.CONTABILIZADA):
    detalles = [
        DetalleAsiento(cuenta_contable=CuentaContable(codigo="2.1.01"), debe=TREINTA, haber=CERO),
        DetalleAsiento(cuenta_contable=CuentaContable(codigo="1.1.01"), debe=CERO, haber=TREINTA),
    ]
    return Transaccion(id=12, tipo=tipo, monto=TREINTA, estado=estado, asiento=AsientoContable(detalles=detalles))


@pytest.fixture
def servicio():
    s = AnulacionService(Mock())
    s.contabilidad = create_autospec(ContabilidadService, instance=True)
    s.ahorros = create_autospec(AhorroService, instance=True)
    s.movimientos = create_autospec(MovimientoRepository, instance=True)
    s.pagos = create_autospec(PagoCuotaRepository, instance=True)
    s.creditos = create_autospec(CreditoRepository, instance=True)
    s.movimientos.por_transaccion.return_value = None
    return s


def preparar(servicio, original):
    servicio.contabilidad.obtener_transaccion.return_value = original
    return original


def test_solo_el_contador_anula(servicio):
    with pytest.raises(SinPermiso):
        servicio.anular(12, "Error", Usuario(id=2, perfil=Perfil(nombre="Administrador")))
    servicio.contabilidad.registrar.assert_not_called()


@pytest.mark.parametrize("original, mensaje", [
    (transaccion(estado=EstadoTransaccion.ANULADA), "ya está anulada"),
    (transaccion(TipoTransaccion.REVERSO), "reverso"),
])
def test_no_anula_dos_veces_ni_un_reverso(servicio, original, mensaje):
    preparar(servicio, original)
    with pytest.raises(ReglaIncumplida, match=mensaje):
        servicio.anular(12, "Error", CONTADOR)
    servicio.contabilidad.registrar.assert_not_called()


def test_el_reverso_intercambia_debe_y_haber(servicio):
    original = preparar(servicio, transaccion())
    reverso = servicio.anular(12, "Error de digitación", CONTADOR)
    assert reverso is servicio.contabilidad.registrar.return_value
    argumentos = servicio.contabilidad.registrar.call_args
    assert argumentos.args[:2] == (TipoTransaccion.REVERSO, TREINTA)
    assert "00000012" in argumentos.args[2] and "Error de digitación" in argumentos.args[2]
    assert argumentos.kwargs["partidas"] == [("2.1.01", CERO, TREINTA), ("1.1.01", TREINTA, CERO)]
    assert original.estado == EstadoTransaccion.ANULADA
    servicio.db.commit.assert_called_once_with()


@pytest.mark.parametrize("movimiento, saldo_final, tipo_reverso", [
    (TipoMovimiento.RETIRO, "130.00", TipoMovimiento.REVERSO_EGRESO),
    (TipoMovimiento.DEPOSITO, "70.00", TipoMovimiento.REVERSO_INGRESO),
    (TipoMovimiento.CREDITO, "70.00", TipoMovimiento.REVERSO_INGRESO),
])
def test_devuelve_el_saldo(servicio, movimiento, saldo_final, tipo_reverso):
    preparar(servicio, transaccion())
    cuenta = CuentaAhorro(saldo=Decimal("100.00"))
    servicio.movimientos.por_transaccion.return_value = Movimiento(cuenta=cuenta, tipo=movimiento, monto=TREINTA)
    reverso = servicio.anular(12, "Error", CONTADOR)
    assert cuenta.saldo == Decimal(saldo_final)
    servicio.ahorros.anotar.assert_called_once_with(cuenta, reverso, tipo_reverso, None)


def test_no_anula_un_deposito_que_ya_se_gasto(servicio):
    original = preparar(servicio, transaccion(TipoTransaccion.DEPOSITO_AHORRO))
    cuenta = CuentaAhorro(saldo=Decimal("29.99"))
    servicio.movimientos.por_transaccion.return_value = Movimiento(
        cuenta=cuenta, tipo=TipoMovimiento.DEPOSITO, monto=TREINTA)
    with pytest.raises(ReglaIncumplida, match="Saldo insuficiente"):
        servicio.anular(12, "Error", CONTADOR)
    assert original.estado == EstadoTransaccion.CONTABILIZADA
    servicio.db.commit.assert_not_called()


def credito(*estados, estado=EstadoCredito.VIGENTE):
    return Credito(id=3, estado=estado, transaccion_entrega_id=12, cuotas=[
        Cuota(numero=n, estado=e, fecha_vencimiento=date(2027, n, 27)) for n, e in enumerate(estados, 1)])


P, G = EstadoCuota.PENDIENTE, EstadoCuota.PAGADA


@pytest.mark.parametrize("tipo", [TipoTransaccion.ENTREGA_CUENTA, TipoTransaccion.ENTREGA_EFECTIVO])
def test_anular_la_entrega_devuelve_el_credito_a_aprobado(servicio, tipo):
    preparar(servicio, transaccion(tipo))
    prestamo = servicio.creditos.por_entrega.return_value = credito(P, EstadoCuota.VENCIDA)
    servicio.anular(12, "Error", CONTADOR)
    assert (prestamo.estado, prestamo.transaccion_entrega_id) == (EstadoCredito.APROBADO, None)
    assert [c.estado for c in prestamo.cuotas] == [P, P]


def test_no_anula_la_entrega_si_hay_cuotas_pagadas(servicio):
    preparar(servicio, transaccion(TipoTransaccion.ENTREGA_EFECTIVO))
    servicio.creditos.por_entrega.return_value = credito(G, P)
    with pytest.raises(ReglaIncumplida, match="cuotas pagadas"):
        servicio.anular(12, "Error", CONTADOR)


def test_anular_el_ultimo_pago_reabre_el_credito(servicio):
    preparar(servicio, transaccion(TipoTransaccion.PAGO_CUOTA))
    prestamo = credito(G, G, estado=EstadoCredito.CANCELADO)
    servicio.pagos.por_transaccion.return_value = PagoCuota(cuota=prestamo.cuotas[1])
    with patch.object(anulacion.reloj, "hoy", return_value=date(2027, 1, 1)):
        servicio.anular(12, "Error", CONTADOR)
    assert prestamo.estado == EstadoCredito.VIGENTE
    assert [c.estado for c in prestamo.cuotas] == [G, P]


def test_anula_el_ultimo_pago_aunque_queden_cuotas_por_pagar(servicio):
    preparar(servicio, transaccion(TipoTransaccion.PAGO_CUOTA))
    prestamo = credito(G, P)
    servicio.pagos.por_transaccion.return_value = PagoCuota(cuota=prestamo.cuotas[0])
    with patch.object(anulacion.reloj, "hoy", return_value=date(2027, 1, 1)):
        servicio.anular(12, "Error", CONTADOR)
    assert [c.estado for c in prestamo.cuotas] == [P, P]


def test_los_pagos_se_anulan_del_ultimo_al_primero(servicio):
    preparar(servicio, transaccion(TipoTransaccion.PAGO_CUOTA))
    prestamo = credito(G, G, P)
    servicio.pagos.por_transaccion.return_value = PagoCuota(cuota=prestamo.cuotas[0])
    with pytest.raises(ReglaIncumplida, match="posteriores"):
        servicio.anular(12, "Error", CONTADOR)
    assert prestamo.cuotas[0].estado == G
