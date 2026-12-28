"""Tabla francesa, fechas y mora. Usa unittest."""
import unittest
from datetime import date
from decimal import Decimal as D

from app.core.errors import ReglaIncumplida
from app.services.amortizacion import calcular_mora, sumar_meses, tabla_francesa

INICIO = date(2026, 1, 31)


class TablaFrancesaTest(unittest.TestCase):
    def test_valores_calculados_a_mano(self):
        # 300 al 12 % anual (1 % mensual) en 3 meses: cuota = 300 × 0,01 ÷ (1 − 1,01⁻³) = 102,01
        filas = tabla_francesa(D(300), D(12), 3, INICIO)
        self.assertEqual(
            [(f.numero, f.interes, f.capital, f.valor_cuota, f.saldo) for f in filas],
            [(1, D("3.00"), D("99.01"), D("102.01"), D("200.99")),
             (2, D("2.01"), D("100.00"), D("102.01"), D("100.99")),
             (3, D("1.01"), D("100.99"), D("102.00"), D("0.00"))])
        self.assertEqual([f.fecha_vencimiento for f in filas],
                         [date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)])

    def test_el_capital_siempre_suma_el_monto(self):
        for monto, tasa, plazo in (("1000", "15", 12), ("333.33", "9.99", 7), ("5000", "15", 48), ("80", "15", 1)):
            with self.subTest(monto=monto, plazo=plazo):
                filas = tabla_francesa(D(monto), D(tasa), plazo, INICIO)
                self.assertEqual(sum(f.capital for f in filas), D(monto))
                self.assertEqual((len(filas), filas[-1].saldo), (plazo, 0))

    def test_tasa_cero_divide_en_partes_iguales(self):
        filas = tabla_francesa(D(100), D(0), 3, INICIO)
        self.assertEqual([f.capital for f in filas], [D("33.33"), D("33.33"), D("33.34")])
        self.assertTrue(all(f.interes == 0 for f in filas))

    def test_monto_demasiado_pequeno_para_el_plazo(self):
        for monto in ("0.10", "10"):
            with self.subTest(monto), self.assertRaises(ReglaIncumplida) as error:
                tabla_francesa(D(monto), D(0), 60, INICIO)
            self.assertEqual(error.exception.campo, "plazo_meses")


class FechasYMoraTest(unittest.TestCase):
    def test_sumar_meses(self):
        casos = [(date(2026, 1, 31), 1, date(2026, 2, 28)), (date(2028, 1, 31), 1, date(2028, 2, 29)),
                 (date(2026, 11, 15), 1, date(2026, 12, 15)), (date(2026, 12, 15), 1, date(2027, 1, 15)),
                 (date(2026, 5, 10), 24, date(2028, 5, 10))]
        for inicio, meses, esperado in casos:
            with self.subTest(inicio=inicio, meses=meses):
                self.assertEqual(sumar_meses(inicio, meses), esperado)

    def test_mora_sobre_el_capital_y_anio_de_360_dias(self):
        vence = date(2026, 1, 1)
        self.assertEqual(calcular_mora(D(1000), D(18), vence, date(2026, 1, 31)), (30, D("15.00")))
        self.assertEqual(calcular_mora(D(1000), D(18), vence, vence), (0, D("0.00")))
        self.assertEqual(calcular_mora(D(1000), D(18), vence, date(2025, 12, 1)), (0, D("0.00")))


if __name__ == "__main__":
    unittest.main()
