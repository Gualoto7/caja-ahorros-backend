"""Depósitos, retiros y aportaciones con repositorios simulados."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, create_autospec

import pytest

from app.core.errors import ErrorContabilizacion, NoEncontrado, ReglaIncumplida
from app.models import CuentaAhorro, CuentaAportaciones, Movimiento, Socio, TipoAportacion, Transaccion, Usuario
from app.models.tipos import Estado, TipoMovimiento, TipoTransaccion
from app.repositories.creditos import CreditoRepository
from app.repositories.socios import CuentaRepository, MovimientoRepository, SocioRepository, TipoAportacionRepository
from app.schemas.socios import DepositoAportacionIn, OperacionAhorroIn, RetiroAportacionIn, TipoAportacionIn
from app.services.ahorros import AhorroService
from app.services.contabilidad import ContabilidadService

CEDULA, NUMERO = "1710034065", "1000000001"
CAJERO = Usuario(id=2, nombres="Cajero")


def registrar(tipo, monto, referencia, usuario, partidas=None):
    return Transaccion(id=8, tipo=tipo, monto=monto, referencia=referencia, usuario=usuario,
                       fecha_hora=datetime(2026, 12, 27, 9, 0))


@pytest.fixture
def socio():
    return Socio(id=1, cedula=CEDULA, nombres="Ana", apellidos="Loor", estado=Estado.ACTIVO)


@pytest.fixture
def ahorro(socio):
    return CuentaAhorro(id=1, numero=NUMERO, saldo=Decimal("100.00"), socio=socio)


@pytest.fixture
def aportes(socio):
    return CuentaAportaciones(id=2, numero="2000000001", saldo=Decimal("50.00"), socio=socio)


@pytest.fixture
def servicio(socio, ahorro, aportes):
    s = AhorroService(Mock())
    s.cuentas = create_autospec(CuentaRepository, instance=True)
    s.socios = create_autospec(SocioRepository, instance=True)
    s.movimientos = create_autospec(MovimientoRepository, instance=True)
    s.tipos = create_autospec(TipoAportacionRepository, instance=True)
    s.creditos = create_autospec(CreditoRepository, instance=True)
    s.contabilidad = create_autospec(ContabilidadService, instance=True)
    s.cuentas.ahorro.return_value = ahorro
    s.cuentas.aportaciones.return_value = aportes
    s.socios.por_cedula.return_value = socio
    s.tipos.obtener.return_value = TipoAportacion(id=3, nombre="Mensual", monto=Decimal("20.00"))
    s.movimientos.guardar.side_effect = lambda m: m
    s.tipos.guardar.side_effect = lambda t: t
    s.contabilidad.registrar.side_effect = registrar
    return s


def operacion(monto, referencia=""):
    return OperacionAhorroIn(numero_cuenta=NUMERO, monto=Decimal(monto), referencia=referencia)


def test_retirar_descuenta_contabiliza_y_devuelve_comprobante(servicio, ahorro):
    comprobante = servicio.retirar(operacion("30.50"), CAJERO)
    assert ahorro.saldo == Decimal("69.50")
    servicio.cuentas.ahorro.assert_called_once_with(NUMERO, bloquear=True)  # evita retiros simultáneos
    servicio.contabilidad.registrar.assert_called_once_with(
        TipoTransaccion.RETIRO_AHORRO, Decimal("30.50"), f"Cuenta {NUMERO}", CAJERO)
    movimiento = servicio.movimientos.guardar.call_args.args[0]
    assert (movimiento.tipo, movimiento.monto) == (TipoMovimiento.RETIRO, Decimal("30.50"))
    assert (comprobante.comprobante, comprobante.saldo_posterior, comprobante.usuario) == (
        "00000008", Decimal("69.50"), "Cajero")
    servicio.db.commit.assert_called_once_with()


def test_depositar_suma_y_conserva_la_referencia(servicio, ahorro):
    comprobante = servicio.depositar(operacion("25", "Papeleta 77"), CAJERO)
    assert ahorro.saldo == comprobante.saldo_posterior == Decimal("125.00")
    assert servicio.contabilidad.registrar.call_args.args == (
        TipoTransaccion.DEPOSITO_AHORRO, Decimal("25"), "Papeleta 77", CAJERO)
    assert servicio.movimientos.guardar.call_args.args[0].tipo == TipoMovimiento.DEPOSITO
    servicio.db.commit.assert_called_once_with()


def test_saldo_insuficiente_no_registra_nada(servicio, ahorro):
    with pytest.raises(ReglaIncumplida, match="Saldo insuficiente"):
        servicio.retirar(operacion("100.01"), CAJERO)
    assert ahorro.saldo == Decimal("100.00")
    servicio.contabilidad.registrar.assert_not_called()
    servicio.db.commit.assert_not_called()


def test_si_falla_el_asiento_no_se_confirma(servicio):
    servicio.contabilidad.registrar.side_effect = ErrorContabilizacion("sin asiento")
    with pytest.raises(ErrorContabilizacion):
        servicio.retirar(operacion("10"), CAJERO)
    servicio.movimientos.guardar.assert_not_called()
    servicio.db.commit.assert_not_called()


@pytest.mark.parametrize("metodo", ["depositar", "retirar"])
def test_socio_inactivo_o_cuenta_inexistente(servicio, socio, ahorro, metodo):
    socio.inactivar()
    with pytest.raises(ReglaIncumplida, match="inactivo"):
        getattr(servicio, metodo)(operacion("10"), CAJERO)
    assert ahorro.saldo == Decimal("100.00")
    servicio.cuentas.ahorro.return_value = None
    with pytest.raises(NoEncontrado):
        getattr(servicio, metodo)(operacion("10"), CAJERO)


# --- Aportaciones ---
@pytest.mark.parametrize("monto, saldo_final", [(None, "70.00"), ("5", "55.00")])
def test_aportacion_usa_el_monto_del_tipo_si_no_se_indica(servicio, aportes, monto, saldo_final):
    datos = DepositoAportacionIn(cedula=CEDULA, tipo_aportacion_id=3, monto=monto)
    servicio.depositar_aportacion(datos, CAJERO)
    assert aportes.saldo == Decimal(saldo_final)
    assert servicio.contabilidad.registrar.call_args.args[0] == TipoTransaccion.DEPOSITO_APORTACION
    assert servicio.movimientos.guardar.call_args.args[0].tipo_aportacion.nombre == "Mensual"
    servicio.db.commit.assert_called_once_with()


def test_aportacion_de_un_socio_inactivo_se_rechaza(servicio, socio, aportes):
    socio.inactivar()
    with pytest.raises(ReglaIncumplida):
        servicio.depositar_aportacion(DepositoAportacionIn(cedula=CEDULA, tipo_aportacion_id=3), CAJERO)
    assert aportes.saldo == Decimal("50.00")


def test_retiro_de_aportaciones_exige_socio_inactivo_y_sin_creditos(servicio, socio, aportes):
    datos = RetiroAportacionIn(cedula=CEDULA, monto=Decimal("50"))
    servicio.creditos.tiene_vigentes.return_value = False
    with pytest.raises(ReglaIncumplida, match="Solo un socio inactivo"):
        servicio.retirar_aportacion(datos, CAJERO)
    socio.inactivar()
    servicio.creditos.tiene_vigentes.return_value = True
    with pytest.raises(ReglaIncumplida, match="créditos vigentes"):
        servicio.retirar_aportacion(datos, CAJERO)
    assert aportes.saldo == Decimal("50.00")
    servicio.creditos.tiene_vigentes.return_value = False
    servicio.retirar_aportacion(datos, CAJERO)
    assert aportes.saldo == 0
    assert servicio.contabilidad.registrar.call_args.args[0] == TipoTransaccion.RETIRO_APORTACION
    servicio.db.commit.assert_called_once_with()


@pytest.mark.parametrize("repositorio, metodo, mensaje", [
    ("socios", "por_cedula", "socio no existe"), ("tipos", "obtener", "tipo de aportación"),
    ("cuentas", "aportaciones", "cuenta de aportaciones"),
])
def test_aportacion_con_datos_inexistentes(servicio, repositorio, metodo, mensaje):
    getattr(getattr(servicio, repositorio), metodo).return_value = None
    with pytest.raises(NoEncontrado, match=mensaje):
        servicio.depositar_aportacion(DepositoAportacionIn(cedula=CEDULA, tipo_aportacion_id=3), CAJERO)


# --- Servicio web de consulta ---
def test_consulta_devuelve_saldo_y_pide_tres_movimientos(servicio):
    transaccion = Transaccion(id=1, fecha_hora=datetime(2026, 12, 27, 9, 0))
    servicio.movimientos.ultimos.return_value = [Movimiento(
        tipo=TipoMovimiento.DEPOSITO, monto=Decimal(100), saldo_posterior=Decimal(100), transaccion=transaccion)]
    resumen = servicio.consultar_resumen(CEDULA, NUMERO)
    servicio.movimientos.ultimos.assert_called_once_with(1, 3)
    assert (resumen.cedula, resumen.cuenta, resumen.saldo_actual) == (CEDULA, NUMERO, 100)
    assert resumen.movimientos[0].fecha == datetime(2026, 12, 27, 9, 0)


def test_consulta_no_revela_la_cuenta_de_otra_persona(servicio):
    with pytest.raises(NoEncontrado) as ajena:
        servicio.consultar_resumen("0926687856", NUMERO)
    servicio.cuentas.ahorro.return_value = None
    with pytest.raises(NoEncontrado) as inexistente:
        servicio.consultar_resumen(CEDULA, "1999999999")
    assert str(ajena.value) == str(inexistente.value)
    servicio.movimientos.ultimos.assert_not_called()


# --- Tipos de aportación ---
def test_nombre_del_tipo_es_unico_pero_se_puede_reeditar(servicio):
    datos = TipoAportacionIn(nombre="Mensual", monto=Decimal(25), periodicidad="mensual")
    servicio.tipos.por_nombre.return_value = None
    assert servicio.crear_tipo(datos).monto == 25
    servicio.db.commit.assert_called_once_with()
    servicio.tipos.por_nombre.return_value = TipoAportacion(id=3, nombre="Mensual")
    with pytest.raises(ReglaIncumplida):
        servicio.crear_tipo(datos)
    assert servicio.editar_tipo(3, datos).monto == 25  # es el mismo registro
    assert servicio.db.commit.call_count == 2
    with pytest.raises(ReglaIncumplida):
        servicio.editar_tipo(4, datos)


def test_no_elimina_un_tipo_con_depositos(servicio):
    servicio.tipos.tiene_movimientos.return_value = True
    with pytest.raises(ReglaIncumplida):
        servicio.eliminar_tipo(3)
    servicio.tipos.eliminar.assert_not_called()
    servicio.tipos.tiene_movimientos.return_value = False
    servicio.eliminar_tipo(3)
    servicio.tipos.eliminar.assert_called_once_with(servicio.tipos.obtener.return_value)
    servicio.db.commit.assert_called_once_with()
