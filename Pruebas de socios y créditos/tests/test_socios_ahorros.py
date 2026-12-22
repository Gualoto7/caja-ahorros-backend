import pytest

from app.core.validadores import cedula_valida
from tests.conftest import API, CEDULA, HASH_DEMO

OTRA_CEDULA = "0926687856"


@pytest.mark.parametrize("cedula, valida", [
    (CEDULA, True), ("1710034064", False), ("9910034065", False), ("171003406", False), ("17100340AB", False),
])
def test_soc_02_algoritmo_de_cedula(cedula, valida):
    assert cedula_valida(cedula) is valida


def test_soc_01_y_06_registra_socio_con_cuenta_de_aportaciones(caja):
    socio = caja.socio()
    assert socio["estado"] == "Activo"
    assert [c["tipo"] for c in socio["cuentas"]] == ["aportaciones"]


def test_soc_01_y_02_rechaza_datos_invalidos_o_repetidos(caja):
    caja.socio()
    datos = {"cedula": CEDULA, "nombres": "Otra", "apellidos": "Persona", "telefono": "0991234567"}
    assert "cédula" in caja.error(409, "POST", "/socios", json=datos)["mensaje"]
    assert caja.error(400, "POST", "/socios", json=datos | {"cedula": "1234567890"})["campo"] == "cedula"
    del datos["telefono"]
    assert caja.error(400, "POST", "/socios", json=datos)["campo"] == "telefono"


def test_soc_03_busca_y_edita(caja):
    socio = caja.socio()
    assert caja.dato("GET", f"/socios?cedula={CEDULA}")["id"] == socio["id"]
    assert caja.dato("GET", "/socios?apellidos=loor")["id"] == socio["id"]
    assert caja.pedir("GET", "/socios?apellidos=%25").json()["data"] == []
    cambio = {"nombres": "María", "apellidos": "Pérez", "telefono": "022345678"}
    assert caja.dato("PUT", f"/socios/{socio['id']}", json=cambio)["telefono"] == "022345678"


def test_soc_04_socio_inactivo_no_opera(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    caja.dato("PATCH", f"/socios/{socio['id']}/estado", json={"activo": False})
    for ruta in ("/ahorros/depositos", "/ahorros/retiros"):
        assert "inactivo" in caja.error(409, "POST", ruta, json={"numero_cuenta": cuenta, "monto": 5})["mensaje"]
    caja.error(409, "POST", f"/socios/{socio['id']}/cuentas-ahorro", json={"deposito_inicial": 50})


def test_soc_05_apertura_con_minimo(caja):
    socio = caja.socio()
    caja.error(409, "POST", f"/socios/{socio['id']}/cuentas-ahorro", json={"deposito_inicial": 9.99})
    primera, segunda = caja.cuenta(socio, 10), caja.cuenta(socio, 30)
    assert primera != segunda and len(primera) == 10
    assert caja.saldo(socio, segunda) == 30


def test_apo_01_tipos_de_aportacion(caja):
    usado, libre = caja.tipo(), caja.tipo("Aportación anual")
    socio = caja.socio()
    caja.dato("POST", "/aportaciones/depositos", json={"cedula": CEDULA, "tipo_aportacion_id": usado["id"]})
    caja.error(409, "DELETE", f"/tipos-aportacion/{usado['id']}", "Administrador")
    caja.pedir("DELETE", f"/tipos-aportacion/{libre['id']}", "Administrador", espera=204)
    caja.error(400, "POST", "/tipos-aportacion", "Administrador",
               json={"nombre": "X", "monto": 5, "periodicidad": "semanal"})
    assert socio


def test_apo_02_deposito_con_comprobante_secuencial(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    uno = caja.dato("POST", "/ahorros/depositos", json={"numero_cuenta": cuenta, "monto": 25.5})
    dos = caja.dato("POST", "/ahorros/depositos", json={"numero_cuenta": cuenta, "monto": 0.1})
    assert int(dos["comprobante"]) == int(uno["comprobante"]) + 1
    assert dos["saldo_posterior"] == 125.6 == caja.saldo(socio, cuenta)
    for monto in (0, -5, 1.005):
        caja.error(400, "POST", "/ahorros/depositos", json={"numero_cuenta": cuenta, "monto": monto})
    caja.error(404, "POST", "/ahorros/depositos", json={"numero_cuenta": "1999999999", "monto": 5})


def test_apo_03_retiro_y_saldo_insuficiente(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    error = caja.error(409, "POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 100.01})
    assert "Saldo insuficiente" in error["mensaje"]
    assert caja.saldo(socio, cuenta) == 100
    assert caja.dato("POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 100})["saldo_posterior"] == 0


def test_apo_04_y_05_aportaciones(caja):
    socio, tipo = caja.socio(), caja.tipo()
    deposito = {"cedula": CEDULA, "tipo_aportacion_id": tipo["id"]}
    assert caja.dato("POST", "/aportaciones/depositos", json=deposito)["monto"] == 20
    caja.dato("POST", "/aportaciones/depositos", json=deposito | {"monto": 80})
    caja.error(404, "POST", "/aportaciones/depositos", json=deposito | {"tipo_aportacion_id": 99})
    retiro = {"cedula": CEDULA, "monto": 100}
    assert "inactivo" in caja.error(409, "POST", "/aportaciones/retiros", json=retiro)["mensaje"]
    credito = caja.credito_vigente(monto=100, plazo=1)
    caja.dato("PATCH", f"/socios/{socio['id']}/estado", json={"activo": False})
    assert "créditos" in caja.error(409, "POST", "/aportaciones/retiros", json=retiro)["mensaje"]
    caja.pagar(credito)
    assert caja.dato("POST", "/aportaciones/retiros", json=retiro)["saldo_posterior"] == 0


def test_apo_06_servicio_web(caja):
    cuenta = caja.cuenta(caja.socio())
    for monto in (1, 2, 3):
        caja.dato("POST", "/ahorros/depositos", json={"numero_cuenta": cuenta, "monto": monto})
    token = caja.dato("POST", "/tokens-consulta", "Administrador", json={"aplicacion": "App"})["token"]
    ruta = f"{API}/consulta"

    def consultar(cedula=CEDULA, numero=cuenta, clave=token):
        return caja.http.get(ruta, params={"cedula": cedula, "cuenta": numero},
                             headers={"Authorization": f"Bearer {clave}"})

    datos = consultar().json()
    assert datos["saldo_actual"] == 106 and [m["monto"] for m in datos["movimientos"]] == [3, 2, 1]
    assert set(datos["movimientos"][0]) == {"fecha", "tipo", "monto", "saldo_posterior"}
    assert caja.http.get(ruta).status_code == 401
    assert consultar(clave="falso", cedula="mal").status_code == 401  # el token se revisa primero
    assert consultar(clave=caja.tokens["Cajero"]).status_code == 401
    assert consultar(cedula="123").status_code == 400
    assert consultar(cedula=OTRA_CEDULA).status_code == 404
    # El token externo no abre ningún otro servicio.
    r = caja.http.get(f"{API}/socios", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_rnf_03_las_claves_se_guardan_con_bcrypt():
    assert HASH_DEMO.startswith("$2b$")
