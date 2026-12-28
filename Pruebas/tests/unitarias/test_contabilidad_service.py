"""Asientos automáticos y plan de cuentas con repositorios simulados."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, create_autospec, patch

import pytest

from app.core.errors import ErrorContabilizacion, NoEncontrado, ReglaIncumplida
from app.models import CuentaContable, Usuario
from app.models.tipos import EstadoTransaccion, TipoCuentaContable, TipoTransaccion
from app.repositories.contabilidad import AsientoRepository, CuentaContableRepository, TransaccionRepository
from app.schemas.contabilidad import CuentaContableEditar, CuentaContableIn
from app.services import contabilidad
from app.services.contabilidad import CERO, ContabilidadService

CIEN = Decimal("100.00")


def cuenta(codigo="1.1.01", **cambios):
    datos = {"id": 1, "nombre": "Caja", "tipo": TipoCuentaContable.ACTIVO, "acepta_movimientos": True, "activa": True}
    return CuentaContable(codigo=codigo, **(datos | cambios))


@pytest.fixture
def servicio():
    s = ContabilidadService(Mock())
    s.cuentas = create_autospec(CuentaContableRepository, instance=True)
    s.transacciones = create_autospec(TransaccionRepository, instance=True)
    s.asientos = create_autospec(AsientoRepository, instance=True)
    s.cuentas.por_codigo.side_effect = cuenta
    s.cuentas.guardar.side_effect = lambda c: c
    s.transacciones.guardar.side_effect = lambda t: t
    return s


@pytest.mark.parametrize("tipo, debe, haber", [
    (TipoTransaccion.DEPOSITO_AHORRO, "1.1.01", "2.1.01"),
    (TipoTransaccion.RETIRO_AHORRO, "2.1.01", "1.1.01"),
    (TipoTransaccion.DEPOSITO_APORTACION, "1.1.01", "3.1.01"),
    (TipoTransaccion.RETIRO_APORTACION, "3.1.01", "1.1.01"),
    (TipoTransaccion.ENTREGA_CUENTA, "1.2.01", "2.1.01"),
    (TipoTransaccion.ENTREGA_EFECTIVO, "1.2.01", "1.1.01"),
])
def test_cada_operacion_usa_sus_cuentas(servicio, tipo, debe, haber):
    usuario, momento = Usuario(id=1), datetime(2026, 12, 27, 23, 59)
    with patch.object(contabilidad.reloj, "ahora", return_value=momento):
        transaccion = servicio.registrar(tipo, CIEN, "Ref", usuario)
    partidas = [(d.cuenta_contable.codigo, d.debe, d.haber) for d in transaccion.asiento.detalles]
    assert partidas == [(debe, CIEN, CERO), (haber, CERO, CIEN)]
    assert transaccion.estado == EstadoTransaccion.CONTABILIZADA
    assert (transaccion.usuario, transaccion.fecha_hora, transaccion.monto) == (usuario, momento, CIEN)
    assert transaccion.asiento.fecha == momento.date()
    servicio.asientos.guardar.assert_called_once_with(transaccion.asiento)
    servicio.db.commit.assert_not_called()  # confirma quien lo llama, junto con el saldo


def test_asiento_descuadrado_no_se_guarda(servicio):
    partidas = [("1.1.01", CIEN, CERO), ("1.2.01", CERO, Decimal("99.99"))]
    with pytest.raises(ErrorContabilizacion, match="no cuadra"):
        servicio.registrar(TipoTransaccion.PAGO_CUOTA, CIEN, "Ref", Usuario(id=1), partidas)
    servicio.asientos.guardar.assert_not_called()


def test_omite_las_partidas_en_cero(servicio):
    partidas = [("1.1.01", CIEN, CERO), ("1.2.01", CERO, CIEN), ("4.1.02", CERO, CERO)]
    transaccion = servicio.registrar(TipoTransaccion.PAGO_CUOTA, CIEN, "Ref", Usuario(id=1), partidas)
    assert [d.cuenta_contable.codigo for d in transaccion.asiento.detalles] == ["1.1.01", "1.2.01"]


@pytest.mark.parametrize("encontrada", [None, cuenta(activa=False), cuenta(acepta_movimientos=False)])
def test_rechaza_cuenta_inexistente_inactiva_o_de_grupo(servicio, encontrada):
    servicio.cuentas.por_codigo.side_effect = None
    servicio.cuentas.por_codigo.return_value = encontrada
    with pytest.raises(ErrorContabilizacion, match="1.1.01"):
        servicio.registrar(TipoTransaccion.DEPOSITO_AHORRO, CIEN, "Ref", Usuario(id=1))
    servicio.asientos.guardar.assert_not_called()


# --- Plan de cuentas ---
def nueva(**cambios):
    datos = {"codigo": "1.1.02", "nombre": "Bancos", "tipo": "activo", "acepta_movimientos": True, "padre_id": 5}
    return CuentaContableIn(**(datos | cambios))


@pytest.fixture
def con_padre(servicio):
    servicio.cuentas.por_codigo.side_effect = None
    servicio.cuentas.por_codigo.return_value = None
    servicio.cuentas.obtener.return_value = cuenta("1.1", id=5, acepta_movimientos=False)
    return servicio


def test_crea_cuenta_hija(con_padre):
    creada = con_padre.crear_cuenta(nueva())
    assert (creada.codigo, creada.nombre, creada.padre_id) == ("1.1.02", "Bancos", 5)
    con_padre.db.commit.assert_called_once_with()


@pytest.mark.parametrize("cambios, campo", [({"tipo": "gasto"}, "tipo"), ({"codigo": "1.10.1"}, "codigo")])
def test_la_hija_debe_coincidir_con_su_padre(con_padre, cambios, campo):
    with pytest.raises(ReglaIncumplida) as error:
        con_padre.crear_cuenta(nueva(**cambios))
    assert error.value.campo == campo
    con_padre.cuentas.guardar.assert_not_called()


def test_el_padre_no_puede_aceptar_movimientos_y_el_codigo_es_unico(con_padre):
    con_padre.cuentas.obtener.return_value = cuenta("1.1", id=5)
    with pytest.raises(ReglaIncumplida, match="acepta movimientos"):
        con_padre.crear_cuenta(nueva())
    con_padre.cuentas.por_codigo.return_value = cuenta("1.1.02")
    with pytest.raises(ReglaIncumplida, match="Ya existe"):
        con_padre.crear_cuenta(nueva())


def test_editar_no_convierte_en_cuenta_de_movimiento_a_una_con_hijas(servicio):
    grupo = cuenta("1.1", acepta_movimientos=False)
    servicio.cuentas.obtener.return_value = grupo
    servicio.cuentas.tiene_hijas.return_value = True
    with pytest.raises(ReglaIncumplida):
        servicio.editar_cuenta(1, CuentaContableEditar(nombre="Fondos", acepta_movimientos=True))
    assert grupo.acepta_movimientos is False
    servicio.editar_cuenta(1, CuentaContableEditar(nombre="Fondos", acepta_movimientos=False, activa=False))
    assert (grupo.nombre, grupo.activa) == ("Fondos", False)
    servicio.db.commit.assert_called_once_with()


@pytest.mark.parametrize("movimientos, hijas, se_elimina", [
    (True, False, False), (False, True, False), (False, False, True),
])
def test_eliminar_cuenta(servicio, movimientos, hijas, se_elimina):
    caja = servicio.cuentas.obtener.return_value = cuenta()
    servicio.cuentas.tiene_movimientos.return_value = movimientos
    servicio.cuentas.tiene_hijas.return_value = hijas
    if se_elimina:
        servicio.eliminar_cuenta(1)
        servicio.cuentas.eliminar.assert_called_once_with(caja)
        servicio.db.commit.assert_called_once_with()
    else:
        with pytest.raises(ReglaIncumplida):
            servicio.eliminar_cuenta(1)
        servicio.cuentas.eliminar.assert_not_called()


def test_busquedas_sin_resultado(servicio):
    servicio.cuentas.obtener.return_value = servicio.transacciones.obtener.return_value = None
    with pytest.raises(NoEncontrado, match="cuenta contable"):
        servicio.eliminar_cuenta(9)
    with pytest.raises(NoEncontrado, match="transacción"):
        servicio.obtener_transaccion(9)
