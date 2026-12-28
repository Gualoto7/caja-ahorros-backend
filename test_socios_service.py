"""Registro de socios y apertura de cuentas."""
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, create_autospec, patch

import pytest

from app.core.errors import NoEncontrado, ReglaIncumplida
from app.models import CuentaAhorro, CuentaAportaciones, Movimiento, Socio, Usuario
from app.models.tipos import Estado, TipoTransaccion
from app.repositories.socios import CuentaRepository, SocioRepository
from app.schemas.socios import CuentaAhorroIn, SocioEditar, SocioIn
from app.services import socios
from app.services.ahorros import AhorroService
from app.services.seguridad import ParametroService
from app.services.socios import SocioService

HOY = date(2026, 12, 27)
DATOS = {"cedula": "1710034065", "nombres": "Ana", "apellidos": "Loor", "telefono": "0991234567"}


@pytest.fixture
def servicio():
    s = SocioService(Mock())
    s.socios = create_autospec(SocioRepository, instance=True)
    s.cuentas = create_autospec(CuentaRepository, instance=True)
    s.parametros = create_autospec(ParametroService, instance=True)
    s.ahorros = create_autospec(AhorroService, instance=True)
    s.socios.por_cedula.return_value = None
    s.socios.obtener.return_value = Socio(id=1, estado=Estado.ACTIVO, **DATOS)
    s.cuentas.existe_numero.return_value = False
    s.parametros.decimal.side_effect = {
        "monto_minimo_apertura": Decimal("10.00"), "tasa_interes_ahorros": Decimal("3.00")}.get
    with patch.object(socios.reloj, "hoy", return_value=HOY):
        yield s


def test_registrar_crea_la_cuenta_de_aportaciones(servicio):
    socio = servicio.registrar(SocioIn(**DATOS))
    assert (socio.cedula, socio.apellidos, socio.fecha_ingreso) == ("1710034065", "Loor", HOY)
    assert len(socio.cuentas) == 1 and isinstance(socio.cuentas[0], CuentaAportaciones)
    numero = socio.cuentas[0].numero
    assert len(numero) == 10 and numero.isdigit() and numero[0] == "2"
    servicio.socios.guardar.assert_called_once_with(socio)
    servicio.db.commit.assert_called_once_with()


def test_registrar_respeta_la_fecha_de_ingreso_enviada(servicio):
    assert servicio.registrar(SocioIn(**DATOS, fecha_ingreso=date(2020, 1, 5))).fecha_ingreso == date(2020, 1, 5)


def test_registrar_rechaza_cedula_repetida(servicio):
    servicio.socios.por_cedula.return_value = Socio(id=9)
    with pytest.raises(ReglaIncumplida) as error:
        servicio.registrar(SocioIn(**DATOS))
    assert error.value.campo == "cedula"
    servicio.socios.guardar.assert_not_called()


def test_si_el_numero_de_cuenta_existe_genera_otro(servicio):
    servicio.cuentas.existe_numero.side_effect = [True, False]
    with patch.object(socios.secrets, "randbelow", side_effect=[7, 8]):
        assert servicio._nuevo_numero("1") == "1000000008"


def test_editar_y_cambiar_estado(servicio):
    socio = servicio.editar(1, SocioEditar(nombres="Ana", apellidos="Vera", telefono="022345678"))
    assert (socio.apellidos, socio.telefono, socio.cedula) == ("Vera", "022345678", "1710034065")
    servicio.db.commit.assert_called_once_with()
    assert servicio.cambiar_estado(1, False).activo is False
    assert servicio.cambiar_estado(1, True).activo is True
    assert servicio.db.commit.call_count == 3


def test_socio_inexistente(servicio):
    servicio.socios.obtener.return_value = None
    with pytest.raises(NoEncontrado):
        servicio.obtener(99)


def test_abrir_cuenta_con_el_minimo_exacto(servicio):
    usuario = Usuario(id=2)
    servicio.ahorros.ingresar.return_value = Mock(spec=Movimiento)
    with patch.object(socios, "crear_comprobante") as comprobante:
        resultado = servicio.abrir_cuenta_ahorro(1, CuentaAhorroIn(deposito_inicial=Decimal("10.00")), usuario)
    assert resultado is comprobante.return_value
    cuenta, monto, tipo, referencia, quien = servicio.ahorros.ingresar.call_args.args
    assert isinstance(cuenta, CuentaAhorro) and cuenta.numero[0] == "1"
    assert (cuenta.tasa_interes, cuenta.fecha_apertura, cuenta.socio.id) == (Decimal("3.00"), HOY, 1)
    assert (monto, tipo, quien) == (Decimal("10.00"), TipoTransaccion.DEPOSITO_AHORRO, usuario)
    servicio.cuentas.guardar.assert_called_once_with(cuenta)
    assert referencia == f"Apertura de cuenta {cuenta.numero}"
    servicio.db.commit.assert_called_once_with()


def test_no_abre_cuenta_bajo_el_minimo_ni_a_un_inactivo(servicio):
    with pytest.raises(ReglaIncumplida, match="mínimo es 10.00"):
        servicio.abrir_cuenta_ahorro(1, CuentaAhorroIn(deposito_inicial=Decimal("9.99")), Usuario(id=2))
    servicio.socios.obtener.return_value.inactivar()
    with pytest.raises(ReglaIncumplida, match="inactivo"):
        servicio.abrir_cuenta_ahorro(1, CuentaAhorroIn(deposito_inicial=Decimal("50")), Usuario(id=2))
    servicio.cuentas.guardar.assert_not_called()
