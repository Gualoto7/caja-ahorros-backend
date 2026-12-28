"""Cédula, contraseñas, tokens y parámetros. Usa unittest."""
import unittest
from datetime import timedelta

from app.core import security
from app.core.errors import DatosInvalidos, NoAutenticado
from app.core.validadores import cedula_valida
from app.services.seguridad import ParametroService


class CedulaTest(unittest.TestCase):
    def test_acepta_cedulas_correctas(self):
        for cedula in ("1710034065", "0926687856", "1700000001"):
            with self.subTest(cedula):
                self.assertTrue(cedula_valida(cedula))

    def test_solo_un_digito_verificador_es_correcto(self):
        validas = [d for d in range(10) if cedula_valida(f"171003406{d}")]
        self.assertEqual(validas, [5])

    def test_rechaza_longitud_letras_provincia_y_tercer_digito(self):
        casos = {"corta": "171003406", "larga": "17100340650", "letras": "17100340AB", "vacía": "",
                 "provincia 00": "0010034065", "dígitos no ASCII": "١٧١٠٠٣٤٠٦٥"}
        for nombre, cedula in casos.items():
            with self.subTest(nombre):
                self.assertFalse(cedula_valida(cedula))

    @staticmethod
    def _alguna_valida(base):
        return any(cedula_valida(base + str(d)) for d in range(10))

    def test_limites_de_provincia_y_tercer_digito(self):
        # Se prueban los diez verificadores: si ninguno sirve, la regla que falla es la del prefijo.
        for prefijo, esperado in (("01", True), ("24", True), ("30", True), ("00", False), ("25", False), ("31", False)):
            with self.subTest(provincia=prefijo):
                self.assertEqual(self._alguna_valida(prefijo + "1003406"), esperado)
        self.assertTrue(self._alguna_valida("175003406"))
        self.assertFalse(self._alguna_valida("176003406"))


class ClaveTest(unittest.TestCase):
    def test_el_hash_no_contiene_la_clave_y_lleva_sal(self):
        uno, dos = security.cifrar_clave("Segura2026*"), security.cifrar_clave("Segura2026*")
        self.assertNotIn("Segura2026*", uno)
        self.assertNotEqual(uno, dos)
        self.assertTrue(security.verificar_clave("Segura2026*", uno))
        self.assertFalse(security.verificar_clave("segura2026*", uno))

    def test_clave_de_mas_de_72_bytes_no_entra(self):
        clave = "a" * 72
        guardada = security.cifrar_clave(clave)
        self.assertTrue(security.verificar_clave(clave, guardada))
        self.assertFalse(security.verificar_clave(clave + "b", guardada))


class TokenTest(unittest.TestCase):
    def setUp(self):
        self.token = security.crear_token("1710034065", security.AMBITO_SISTEMA, timedelta(minutes=5))

    def test_devuelve_el_sujeto(self):
        self.assertEqual(security.leer_token(self.token, security.AMBITO_SISTEMA), "1710034065")

    def test_rechaza_vacio_alterado_vencido_y_de_otro_ambito(self):
        vencido = security.crear_token("1710034065", security.AMBITO_SISTEMA, timedelta(seconds=-1))
        cabecera, _, firma = self.token.split(".")
        casos = [
            (None, security.AMBITO_SISTEMA, "Falta el token"),
            (f"{cabecera}.e30.{firma}", security.AMBITO_SISTEMA, "no es válido"),
            (vencido, security.AMBITO_SISTEMA, "ya venció"),
            (self.token, security.AMBITO_CONSULTA, "no sirve"),
        ]
        for token, ambito, mensaje in casos:
            with self.subTest(mensaje), self.assertRaisesRegex(NoAutenticado, mensaje):
                security.leer_token(token, ambito)


class ValidarParametroTest(unittest.TestCase):
    def test_normaliza_valores_correctos(self):
        self.assertEqual(ParametroService._validar("tasa_mora", "20"), "20.00")
        self.assertEqual(ParametroService._validar("tasa_mora", "0"), "0.00")
        self.assertEqual(ParametroService._validar("plazo_maximo_meses", "012"), "12")
        for limite in ("1", "600"):
            self.assertEqual(ParametroService._validar("plazo_maximo_meses", limite), limite)

    def test_rechaza_valores_incorrectos(self):
        casos = [("tasa_mora", v) for v in ("-0.01", "abc", "NaN", "Infinity", "1.234", "1000000")]
        casos += [("plazo_maximo_meses", v) for v in ("0", "601", "12.5", "-3", "")]
        for clave, valor in casos:
            with self.subTest(clave=clave, valor=valor), self.assertRaises(DatosInvalidos) as error:
                ParametroService._validar(clave, valor)
            self.assertEqual(error.exception.campo, "valor")


if __name__ == "__main__":
    unittest.main()
