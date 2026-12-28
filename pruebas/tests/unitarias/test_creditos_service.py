"""Ciclo de vida del crédito con repositorios simulados."""
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import Mock, create_autospec, patch

import pytest

from app.core.errors import DatosInvalidos, NoEncontrado, ReglaIncumplida, SinPermiso
from app.models import Credito, CuentaAhorro, Cuota, Movimiento, Perfil, Socio, Transaccion, Usuario
from app.models.tipos import (
    Estado, EstadoCredito, EstadoCuota, ResultadoAprobacion, TipoMovimiento, TipoTransaccion,
)
from app.repositories.creditos import CreditoRepository, PagoCuotaRepository
from app.repositories.socios import CuentaRepository, SocioRepository
from app.schemas.creditos import EntregaIn, PagoIn, ResolucionIn, SolicitudIn
from app.services import creditos
from app.services.ahorros import AhorroService
from app.services.contabilidad import ContabilidadService
from app.services.creditos import CreditoService, saldo_capital
from app.services.seguridad import ParametroService

HOY, CEDULA = date(2026, 12, 27), "1710034065"
CERO = Decimal("0.00")
ANALISTA = Usuario(id=3, nombres="Analista", perfil=Perfil(nombre="Analista de crédito"))
CAJERO = Usuario(id=2, nombres="Cajero", perfil=Perfil(nombre="Cajero"))
PENDIENTE, PAGADA = EstadoCuota.PENDIENTE, EstadoCuota.PAGADA


@pytest.fixture
def servicio():
    s = CreditoService(Mock())
    s.creditos = create_autospec(CreditoRepository, instance=True)
    s.pagos = create_autospec(PagoCuotaRepository, instance=True)
    s.socios = create_autospec(SocioRepository, instance=True)
    s.cuentas = create_autospec(CuentaRepository, instance=True)
    s.parametros = create_autospec(ParametroService, instance=True)
    s.contabilidad = create_autospec(ContabilidadService, instance=True)
    s.ahorros = create_autospec(AhorroService, instance=True)
    s.socios.por_cedula.return_value = Socio(id=1, cedula=CEDULA, estado=Estado.ACTIVO)
    s.creditos.guardar.side_effect = lambda c: c
    s.creditos.tiene_mora.return_value = False
    s.creditos.filtrar.return_value = []
    s.cuentas.total_socio.return_value = Decimal("100.00")
    s.parametros.entero.return_value = 48
    s.parametros.decimal.side_effect = {
        "tasa_interes_creditos": Decimal("15.00"), "factor_maximo_credito": Decimal("3.00"),
        "tasa_mora": Decimal("18.00")}.get
    s.contabilidad.registrar.return_value = Transaccion(id=50, fecha_hora=datetime(2026, 12, 27, 9))
    with patch.object(creditos.reloj, "hoy", return_value=HOY):
        yield s


def credito(estado=EstadoCredito.VIGENTE, cuotas=((date(2027, 1, 27), PENDIENTE), (date(2027, 2, 27), PENDIENTE))):
    return Credito(
        id=5, socio_id=1, socio=Socio(id=1, estado=Estado.ACTIVO), estado=estado, monto=Decimal("200.00"),
        plazo_meses=len(cuotas), tasa_anual=Decimal("15.00"),
        cuotas=[Cuota(numero=n, fecha_vencimiento=f, estado=e, capital=Decimal("100.00"), interes=Decimal("2.50"),
                      valor_cuota=Decimal("102.50"), saldo=Decimal(100 * (len(cuotas) - n)))
                for n, (f, e) in enumerate(cuotas, 1)])


def solicitud(monto="300.00", plazo=12):
    return SolicitudIn(cedula=CEDULA, monto=Decimal(monto), plazo_meses=plazo, destino="Negocio")


# --- Solicitud ---
def test_solicitud_en_el_limite_exacto_queda_solicitada(servicio):
    resultado = servicio.solicitar(solicitud("300.00", 48), CAJERO)
    assert (resultado.estado, resultado.aprobacion) == (EstadoCredito.SOLICITADO, None)
    assert (resultado.tasa_anual, resultado.fecha_solicitud) == (Decimal("15.00"), HOY)
    servicio.db.commit.assert_called_once_with()


@pytest.mark.parametrize("datos, preparar, motivo", [
    (solicitud("300.01"), lambda s: None, "límite de 300.00"),
    (solicitud(plazo=49), lambda s: None, "máximo de 48 meses"),
    (solicitud(), lambda s: setattr(s.creditos.tiene_mora, "return_value", True), "cuotas en mora"),
    (solicitud(), lambda s: s.socios.por_cedula.return_value.inactivar(), "inactivo"),
])
def test_cada_regla_rechaza_por_separado(servicio, datos, preparar, motivo):
    preparar(servicio)
    resultado = servicio.solicitar(datos, CAJERO)
    assert resultado.estado == EstadoCredito.RECHAZADO
    assert resultado.aprobacion.resultado == ResultadoAprobacion.RECHAZO_AUTOMATICO
    assert motivo in resultado.aprobacion.observacion and ";" not in resultado.aprobacion.observacion


def test_el_limite_descuenta_lo_que_el_socio_ya_debe(servicio):
    """Detectó un defecto real: los mismos ahorros respaldaban varios créditos."""
    servicio.creditos.filtrar.return_value = [credito(cuotas=((HOY, PAGADA), (date(2027, 1, 27), PENDIENTE)))]
    assert servicio.solicitar(solicitud("200.00"), CAJERO).estado == EstadoCredito.SOLICITADO
    rechazado = servicio.solicitar(solicitud("200.01"), CAJERO)
    assert "límite de 200.00" in rechazado.aprobacion.observacion
    servicio.creditos.filtrar.assert_called_with(socio_id=1)


def test_solicitud_que_no_se_puede_amortizar_no_se_guarda(servicio):
    with pytest.raises(ReglaIncumplida, match="demasiado pequeño"):
        servicio.solicitar(solicitud("0.10", 48), CAJERO)
    servicio.db.commit.assert_not_called()


def test_solicitud_de_un_socio_inexistente(servicio):
    servicio.socios.por_cedula.return_value = None
    with pytest.raises(NoEncontrado):
        servicio.solicitar(solicitud(), CAJERO)


# --- Aprobación ---
def test_aprobar_genera_la_tabla_de_amortizacion(servicio):
    servicio.creditos.bloqueado.return_value = pedido = credito(EstadoCredito.SOLICITADO, cuotas=())
    pedido.plazo_meses = 3
    servicio.resolver(5, ResolucionIn(aprobar=True, observacion="Capacidad verificada"), ANALISTA)
    assert pedido.estado == EstadoCredito.APROBADO
    assert len(pedido.cuotas) == 3 and sum(c.capital for c in pedido.cuotas) == Decimal("200.00")
    assert (pedido.aprobacion.usuario, pedido.aprobacion.observacion) == (ANALISTA, "Capacidad verificada")
    assert pedido.aprobacion.resultado == ResultadoAprobacion.APROBADO
    servicio.db.commit.assert_called_once_with()


def test_rechazar_no_genera_cuotas(servicio):
    servicio.creditos.bloqueado.return_value = pedido = credito(EstadoCredito.SOLICITADO, cuotas=())
    servicio.resolver(5, ResolucionIn(aprobar=False, observacion="Sin garantía"), ANALISTA)
    assert (pedido.estado, pedido.cuotas) == (EstadoCredito.RECHAZADO, [])
    assert pedido.aprobacion.resultado == ResultadoAprobacion.RECHAZADO


def test_solo_el_analista_resuelve_y_una_sola_vez(servicio):
    datos = ResolucionIn(aprobar=True, observacion="ok")
    with pytest.raises(SinPermiso):
        servicio.resolver(5, datos, CAJERO)
    servicio.creditos.bloqueado.assert_not_called()
    servicio.creditos.bloqueado.return_value = credito(EstadoCredito.APROBADO)
    with pytest.raises(ReglaIncumplida, match="Aprobado"):
        servicio.resolver(5, datos, ANALISTA)
    servicio.creditos.bloqueado.return_value = None
    with pytest.raises(NoEncontrado):
        servicio.resolver(5, datos, ANALISTA)


# --- Entrega ---
def test_entrega_en_efectivo_recalcula_vencimientos(servicio):
    servicio.creditos.bloqueado.return_value = aprobado = credito(EstadoCredito.APROBADO, ((HOY, PENDIENTE),) * 2)
    servicio.entregar(5, EntregaIn(forma="efectivo"), CAJERO)
    assert (aprobado.estado, aprobado.transaccion_entrega_id) == (EstadoCredito.VIGENTE, 50)
    assert [c.fecha_vencimiento for c in aprobado.cuotas] == [date(2027, 1, 27), date(2027, 2, 27)]
    servicio.contabilidad.registrar.assert_called_once_with(
        TipoTransaccion.ENTREGA_EFECTIVO, Decimal("200.00"), "Crédito 5", CAJERO)
    servicio.ahorros.ingresar.assert_not_called()
    servicio.db.commit.assert_called_once_with()


def test_entrega_en_cuenta_acredita_el_monto(servicio):
    servicio.creditos.bloqueado.return_value = aprobado = credito(EstadoCredito.APROBADO)
    cuenta = servicio.cuentas.ahorro.return_value = CuentaAhorro(numero="1000000001", socio_id=1)
    servicio.ahorros.ingresar.return_value = Movimiento(transaccion=Transaccion(id=51))
    servicio.entregar(5, EntregaIn(forma="cuenta", numero_cuenta="1000000001"), CAJERO)
    servicio.ahorros.ingresar.assert_called_once_with(
        cuenta, Decimal("200.00"), TipoTransaccion.ENTREGA_CUENTA, "Crédito 5", CAJERO,
        tipo_movimiento=TipoMovimiento.CREDITO)
    assert aprobado.transaccion_entrega_id == 51
    servicio.contabilidad.registrar.assert_not_called()


def test_entrega_rechaza_cuenta_ajena_faltante_o_socio_inactivo(servicio):
    servicio.creditos.bloqueado.return_value = aprobado = credito(EstadoCredito.APROBADO)
    with pytest.raises(DatosInvalidos):
        servicio.entregar(5, EntregaIn(forma="cuenta"), CAJERO)
    servicio.cuentas.ahorro.return_value = CuentaAhorro(numero="1000000002", socio_id=99)
    with pytest.raises(NoEncontrado):
        servicio.entregar(5, EntregaIn(forma="cuenta", numero_cuenta="1000000002"), CAJERO)
    aprobado.socio.inactivar()
    with pytest.raises(ReglaIncumplida):
        servicio.entregar(5, EntregaIn(forma="efectivo"), CAJERO)
    assert aprobado.estado == EstadoCredito.APROBADO
    servicio.db.commit.assert_not_called()


# --- Pagos ---
def test_pago_con_mora_reparte_el_asiento(servicio):
    # Venció hace 20 días: 100 × 18 % × 20 ÷ 360 = 1,00 de mora
    servicio.creditos.bloqueado.return_value = prestamo = credito(
        EstadoCredito.EN_MORA, ((date(2026, 12, 7), EstadoCuota.VENCIDA), (date(2027, 1, 7), PENDIENTE)))
    recibo = servicio.pagar(5, PagoIn(monto=Decimal("103.50")), CAJERO)
    assert servicio.contabilidad.registrar.call_args.kwargs["partidas"] == [
        ("1.1.01", Decimal("103.50"), CERO), ("1.2.01", CERO, Decimal("100.00")),
        ("4.1.01", CERO, Decimal("2.50")), ("4.1.02", CERO, Decimal("1.00"))]
    assert servicio.contabilidad.registrar.call_args.args[2] == "Crédito 5, cuota 1"
    servicio.db.commit.assert_called_once_with()
    assert (recibo.numero_cuota, recibo.interes_mora, recibo.total, recibo.saldo_capital) == (
        1, Decimal("1.00"), Decimal("103.50"), Decimal("100"))
    pago = servicio.pagos.guardar.call_args.args[0]
    assert (pago.cuota, pago.monto, pago.interes_mora) == (prestamo.cuotas[0], Decimal("103.50"), Decimal("1.00"))
    assert [c.estado for c in prestamo.cuotas] == [PAGADA, PENDIENTE]
    assert prestamo.estado == recibo.estado_credito == EstadoCredito.VIGENTE


def test_pagar_la_ultima_cuota_cancela_el_credito(servicio):
    servicio.creditos.bloqueado.return_value = prestamo = credito(cuotas=((HOY, PAGADA), (HOY, PENDIENTE)))
    assert servicio.pagar(5, PagoIn(monto=Decimal("102.50")), CAJERO).estado_credito == EstadoCredito.CANCELADO
    assert prestamo.cuota_pendiente is None


@pytest.mark.parametrize("monto", ["102.49", "102.51"])
def test_el_pago_debe_ser_exacto(servicio, monto):
    servicio.creditos.bloqueado.return_value = prestamo = credito()
    with pytest.raises(ReglaIncumplida, match="cuota 1 es 102.50"):
        servicio.pagar(5, PagoIn(monto=Decimal(monto)), CAJERO)
    assert prestamo.cuotas[0].estado == PENDIENTE
    servicio.contabilidad.registrar.assert_not_called()


def test_proximo_pago_de_un_credito_no_entregado(servicio):
    servicio.creditos.bloqueado.return_value = credito(EstadoCredito.APROBADO)
    with pytest.raises(ReglaIncumplida):
        servicio.proximo_pago(5)


# --- Consultas y tarea diaria ---
def test_actualizar_estados_cuenta_solo_los_que_cambian(servicio):
    # Uno cambia y dos no. Con uno y uno, la prueba pasaba aunque la comparación estuviera invertida.
    vencido, al_dia, otro = credito(cuotas=((date(2026, 12, 26), PENDIENTE),)), credito(), credito()
    servicio.creditos.entregados.return_value = [vencido, al_dia, otro]
    resultado = servicio.actualizar_estados()
    assert (resultado.creditos_revisados, resultado.creditos_modificados) == (3, 1)
    servicio.db.commit.assert_called_once_with()
    assert (vencido.estado, al_dia.estado) == (EstadoCredito.EN_MORA, EstadoCredito.VIGENTE)


def test_listar_filtra_por_el_socio_de_la_cedula(servicio):
    servicio.listar(EstadoCredito.VIGENTE, CEDULA)
    servicio.creditos.filtrar.assert_called_once_with(EstadoCredito.VIGENTE, 1)
    servicio.socios.por_cedula.return_value = None
    with pytest.raises(NoEncontrado):
        servicio.listar(None, CEDULA)


def test_saldo_capital_solo_cuenta_creditos_entregados():
    cuotas = ((HOY, PAGADA), (HOY, PENDIENTE), (HOY, EstadoCuota.VENCIDA))
    assert saldo_capital(credito(EstadoCredito.EN_MORA, cuotas)) == Decimal("200.00")
    assert saldo_capital(credito(EstadoCredito.APROBADO, cuotas)) == CERO
