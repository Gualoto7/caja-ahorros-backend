from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.errors import ReglaIncumplida
from app.services.amortizacion import calcular_mora, sumar_meses, tabla_francesa
from app.services.tareas_diarias import actualizar_creditos
from tests.conftest import CEDULA


@pytest.mark.parametrize("monto, tasa, plazo", [("1000", "15", 12), ("333.33", "9.99", 7), ("5000", "0", 36), ("80", "15", 1)])
def test_cre_04_tabla_francesa(monto, tasa, plazo):
    filas = tabla_francesa(Decimal(monto), Decimal(tasa), plazo, date(2026, 1, 31))
    assert sum(f.capital for f in filas) == Decimal(monto) and filas[-1].saldo == 0
    assert len({f.valor_cuota for f in filas[:-1]}) <= 1
    assert all(f.valor_cuota == f.capital + f.interes for f in filas)


def test_cre_04_valores_conocidos():
    primera = tabla_francesa(Decimal(1000), Decimal(12), 12, date(2026, 1, 15))[0]
    assert (primera.valor_cuota, primera.interes, primera.capital) == (Decimal("88.85"), Decimal("10.00"), Decimal("78.85"))
    with pytest.raises(ReglaIncumplida):
        tabla_francesa(Decimal("0.10"), Decimal(15), 48, date(2026, 1, 1))


def test_fechas_y_mora():
    assert sumar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert sumar_meses(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert calcular_mora(Decimal(100), Decimal(18), date(2026, 1, 1), date(2026, 1, 11)) == (10, Decimal("0.50"))
    assert calcular_mora(Decimal(100), Decimal(18), date(2026, 1, 1), date(2025, 12, 1)) == (0, Decimal("0.00"))


def test_cre_01_solicitud(caja):
    caja.cuenta(caja.socio())
    assert caja.solicitud(monto=300)["estado"] == "Solicitado"
    caja.error(404, "POST", "/creditos", json={
        "cedula": "0926687856", "monto": 10, "plazo_meses": 1, "destino": "x"})


def test_cre_02_rechazos_automaticos(caja, avanzar):
    socio = caja.socio()
    caja.cuenta(socio)
    caja.credito_vigente(monto=100)
    avanzar(45)
    credito = caja.solicitud(monto=300.01, plazo=49)
    motivo = credito["aprobacion"]["observacion"]
    assert credito["estado"] == "Rechazado"
    assert "mora" in motivo and "plazo" in motivo and "límite de 300.00" in motivo
    caja.dato("PATCH", f"/socios/{socio['id']}/estado", json={"activo": False})
    assert "inactivo" in caja.solicitud(monto=1, plazo=1)["aprobacion"]["observacion"]


def test_cre_03_solo_el_analista_resuelve(caja):
    caja.cuenta(caja.socio())
    credito = caja.solicitud()
    datos = {"aprobar": True, "observacion": "ok"}
    caja.error(403, "POST", f"/creditos/{credito['id']}/resolucion", "Cajero", json=datos)
    caja.error(403, "POST", f"/creditos/{credito['id']}/resolucion", "Administrador", json=datos)
    aprobado = caja.aprobar(credito)
    assert aprobado["estado"] == "Aprobado" and len(aprobado["cuotas"]) == 3
    assert aprobado["aprobacion"]["usuario"]["nombres"] == "Analista de crédito Demo"
    caja.error(409, "POST", f"/creditos/{credito['id']}/resolucion", "Analista de crédito", json=datos)
    assert caja.aprobar(caja.solicitud(), aprobar=False)["estado"] == "Rechazado"


def test_cre_05_entrega_en_cuenta(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    credito = caja.solicitud()
    ruta = f"/creditos/{credito['id']}/entrega"
    caja.error(409, "POST", ruta, json={"forma": "efectivo"})  # todavía no está aprobado
    caja.aprobar(credito)
    caja.error(400, "POST", ruta, json={"forma": "cuenta"})
    ajena = caja.cuenta(caja.socio("0926687856", "Vera"))
    caja.error(404, "POST", ruta, json={"forma": "cuenta", "numero_cuenta": ajena})
    assert caja.dato("POST", ruta, json={"forma": "cuenta", "numero_cuenta": cuenta})["estado"] == "Vigente"
    assert caja.saldo(socio, cuenta) == 300
    caja.error(409, "POST", ruta, json={"forma": "efectivo"})


def test_cre_06_y_07_pagos_mora_y_cancelacion(caja, avanzar):
    caja.cuenta(caja.socio())
    credito = caja.credito_vigente()
    avanzar((date.fromisoformat(credito["cuotas"][0]["fecha_vencimiento"]) - date.today()).days + 10)
    actualizar_creditos()  # tarea diaria
    ruta = f"/creditos/{credito['id']}"
    assert caja.dato("GET", ruta)["estado"] == "EnMora"
    pago = caja.dato("GET", ruta + "/proximo-pago")
    esperado = round(credito["cuotas"][0]["capital"] * 0.18 * 10 / 360, 2)
    assert pago["dias_mora"] == 10 and pago["interes_mora"] == pytest.approx(esperado)
    assert "valor a pagar" in caja.error(409, "POST", ruta + "/pagos", json={"monto": 1})["mensaje"]
    recibo = caja.pagar(credito)
    assert recibo["numero_cuota"] == 1 and recibo["estado_credito"] == "Vigente"
    asiento = caja.dato("GET", f"/transacciones/{recibo['transaccion_id']}", "Contador")["asiento"]
    assert [d["codigo"] for d in asiento["detalles"]] == ["1.1.01", "1.2.01", "4.1.01", "4.1.02"]
    caja.pagar(credito)
    final = caja.pagar(credito)
    assert final["estado_credito"] == "Cancelado" and final["saldo_capital"] == 0
    caja.error(409, "POST", ruta + "/pagos", json={"monto": 1})


def test_el_plazo_corre_desde_la_entrega(caja, avanzar):
    caja.cuenta(caja.socio())
    credito = caja.solicitud()
    caja.aprobar(credito)
    avanzar(20)
    entregado = caja.dato("POST", f"/creditos/{credito['id']}/entrega", json={"forma": "efectivo"})
    assert entregado["cuotas"][0]["fecha_vencimiento"] >= str(date.today() + timedelta(days=47))
    assert caja.pedir("GET", f"/creditos?cedula={CEDULA}&estado=Vigente").json()["data"]
