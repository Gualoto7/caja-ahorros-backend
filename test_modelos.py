"""Reglas que viven en las entidades. Usa unittest."""
import unittest
from datetime import date, datetime
from decimal import Decimal

from app.core.errors import ReglaIncumplida
from app.models import (
    AsientoContable, Credito, CuentaAhorro, Cuota, DetalleAsiento, Movimiento, Socio, Transaccion,
)
from app.models.tipos import Estado, EstadoCredito, EstadoCuota

HOY = date(2026, 12, 27)
AYER, MANANA = date(2026, 12, 26), date(2026, 12, 28)
PENDIENTE, VENCIDA, PAGADA = EstadoCuota.PENDIENTE, EstadoCuota.VENCIDA, EstadoCuota.PAGADA


class CuentaTest(unittest.TestCase):
    def setUp(self):
        self.cuenta = CuentaAhorro(saldo=Decimal("100.00"))

    def test_depositar_suma_centavos_exactos(self):
        self.cuenta.depositar(Decimal("0.10"))
        self.cuenta.depositar(Decimal("0.20"))
        self.assertEqual(self.cuenta.saldo, Decimal("100.30"))

    def test_se_puede_retirar_todo_el_saldo(self):
        self.cuenta.retirar(Decimal("100.00"))
        self.assertEqual(self.cuenta.saldo, 0)

    def test_un_centavo_de_mas_se_rechaza_y_el_saldo_no_cambia(self):
        with self.assertRaisesRegex(ReglaIncumplida, "Saldo disponible: 100.00") as error:
            self.cuenta.retirar(Decimal("100.01"))
        self.assertEqual(error.exception.campo, "monto")
        self.assertEqual(self.cuenta.saldo, Decimal("100.00"))


class SocioTest(unittest.TestCase):
    def test_activar_e_inactivar(self):
        socio = Socio(estado=Estado.ACTIVO)
        socio.inactivar()
        self.assertFalse(socio.activo)
        socio.activar()
        self.assertTrue(socio.activo)


class CreditoTest(unittest.TestCase):
    @staticmethod
    def credito(estado, *cuotas):
        return Credito(estado=estado, cuotas=[
            Cuota(numero=n, fecha_vencimiento=f, estado=e) for n, (f, e) in enumerate(cuotas, 1)])

    def test_estado_segun_vencimientos_y_pagos(self):
        casos = [
            ("vence hoy: aún no es mora", EstadoCredito.VIGENTE, [(HOY, PENDIENTE)], EstadoCredito.VIGENTE),
            ("venció ayer", EstadoCredito.VIGENTE, [(AYER, PENDIENTE), (MANANA, PENDIENTE)], EstadoCredito.EN_MORA),
            ("se puso al día", EstadoCredito.EN_MORA, [(AYER, PAGADA), (MANANA, PENDIENTE)], EstadoCredito.VIGENTE),
            ("todo pagado", EstadoCredito.EN_MORA, [(AYER, PAGADA), (MANANA, PAGADA)], EstadoCredito.CANCELADO),
            ("se anuló un pago", EstadoCredito.CANCELADO, [(AYER, PENDIENTE)], EstadoCredito.EN_MORA),
        ]
        for nombre, inicial, cuotas, esperado in casos:
            with self.subTest(nombre):
                credito = self.credito(inicial, *cuotas)
                credito.actualizar_estado(HOY)
                self.assertEqual(credito.estado, esperado)

    def test_marca_solo_las_cuotas_vencidas(self):
        credito = self.credito(EstadoCredito.VIGENTE, (AYER, PAGADA), (AYER, PENDIENTE), (HOY, VENCIDA))
        credito.actualizar_estado(HOY)
        self.assertEqual([c.estado for c in credito.cuotas], [PAGADA, VENCIDA, PENDIENTE])

    def test_no_cambia_un_credito_que_no_se_ha_entregado(self):
        for estado in (EstadoCredito.SOLICITADO, EstadoCredito.APROBADO, EstadoCredito.RECHAZADO):
            with self.subTest(estado):
                credito = self.credito(estado, (AYER, PENDIENTE))
                credito.actualizar_estado(HOY)
                self.assertEqual((credito.estado, credito.cuotas[0].estado), (estado, PENDIENTE))

    def test_cuota_pendiente_es_la_mas_antigua_sin_pagar(self):
        credito = self.credito(EstadoCredito.EN_MORA, (AYER, PAGADA), (AYER, VENCIDA), (MANANA, PENDIENTE))
        self.assertEqual(credito.cuota_pendiente.numero, 2)
        self.assertIsNone(self.credito(EstadoCredito.CANCELADO, (AYER, PAGADA)).cuota_pendiente)


class AsientoTest(unittest.TestCase):
    def test_cuadra_solo_con_dos_partidas_iguales_y_mayores_a_cero(self):
        casos = [([(10, 0), (0, 10)], True), ([(10, 0), (0, 6), (0, 4)], True), ([(10, 0), (0, 9)], False),
                 ([(0, 0), (0, 0)], False), ([(10, 10)], False), ([], False)]
        for partidas, esperado in casos:
            with self.subTest(partidas):
                asiento = AsientoContable(detalles=[
                    DetalleAsiento(debe=Decimal(d), haber=Decimal(h)) for d, h in partidas])
                self.assertIs(asiento.esta_cuadrado(), esperado)


class TransaccionTest(unittest.TestCase):
    def test_comprobante_de_ocho_digitos_y_fecha_del_movimiento(self):
        transaccion = Transaccion(id=42, fecha_hora=datetime(2026, 12, 27, 9, 0))
        self.assertEqual(transaccion.comprobante, "00000042")
        self.assertEqual(Movimiento(transaccion=transaccion).fecha, datetime(2026, 12, 27, 9, 0))


if __name__ == "__main__":
    unittest.main()
