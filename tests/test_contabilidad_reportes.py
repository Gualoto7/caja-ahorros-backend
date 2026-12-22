from datetime import date, timedelta
from io import BytesIO

from openpyxl import load_workbook

from app.services import tareas_diarias
from tests.conftest import CEDULA

RANGO = f"?desde={date.today() - timedelta(days=2)}&hasta={date.today() + timedelta(days=2)}"
CONTADOR = "Contador"


def libro(caja):
    return caja.dato("GET", "/reportes/libro-diario" + RANGO, CONTADOR)


def anular(caja, id_, perfil=CONTADOR):
    return caja.pedir("POST", f"/transacciones/{id_}/anulacion", perfil, json={"motivo": "Error de digitación"})


def test_ing_01_y_02_diario_con_asiento_cuadrado(caja):
    caja.cuenta(caja.socio())
    resumen = caja.dato("GET", "/transacciones", CONTADOR)
    assert resumen["usuario"]["nombres"] == "Cajero Demo" and resumen["referencia"] and resumen["fecha_hora"]
    detalle = caja.dato("GET", f"/transacciones/{resumen['id']}", CONTADOR)
    assert detalle["estado"] == "Contabilizada"
    assert [(d["codigo"], d["debe"], d["haber"]) for d in detalle["asiento"]["detalles"]] == [
        ("1.1.01", 100, 0), ("2.1.01", 0, 100)]


def test_ing_03_sin_asiento_se_revierte_todo(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    cuentas = {c["codigo"]: c for c in caja.pedir("GET", "/cuentas-contables", CONTADOR).json()["data"]}
    caja.dato("PUT", f"/cuentas-contables/{cuentas['1.1.01']['id']}", CONTADOR,
              json={"nombre": "Caja", "acepta_movimientos": True, "activa": False})
    antes = libro(caja)
    error = caja.error(409, "POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 40})
    assert "revertida" in error["mensaje"]
    assert caja.saldo(socio, cuenta) == 100 and libro(caja) == antes
    assert len(caja.pedir("GET", "/transacciones", CONTADOR).json()["data"]) == 1


def test_ing_04_anula_con_reverso_del_contador(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    retiro = caja.dato("POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 30})["transaccion_id"]
    assert anular(caja, retiro, "Cajero").status_code == 403
    assert anular(caja, retiro, "Administrador").status_code == 403
    reverso = anular(caja, retiro).json()["data"][0]
    assert reverso["tipo"] == "Reverso" and reverso["usuario"]["nombres"] == "Contador Demo"
    assert caja.dato("GET", f"/transacciones/{retiro}", CONTADOR)["estado"] == "Anulada"
    assert caja.saldo(socio, cuenta) == 100
    assert anular(caja, retiro).status_code == 409 and anular(caja, reverso["id"]).status_code == 409


def test_ing_04_no_anula_un_deposito_ya_gastado(caja):
    socio = caja.socio()
    cuenta = caja.cuenta(socio)
    caja.dato("POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 60})
    assert anular(caja, 1).status_code == 409
    assert caja.saldo(socio, cuenta) == 40 and caja.dato("GET", "/transacciones/1", CONTADOR)["estado"] == "Contabilizada"


def test_ing_04_anula_pagos_y_entrega_en_orden(caja):
    caja.cuenta(caja.socio())
    credito = caja.credito_vigente(plazo=2)
    entrega = caja.dato("GET", "/transacciones", CONTADOR)["id"]
    uno, dos = caja.pagar(credito)["transaccion_id"], caja.pagar(credito)["transaccion_id"]
    ruta = f"/creditos/{credito['id']}"
    assert caja.dato("GET", ruta)["estado"] == "Cancelado"
    assert anular(caja, uno).status_code == 409 and anular(caja, entrega).status_code == 409
    assert anular(caja, dos).status_code == 201
    assert caja.dato("GET", ruta)["estado"] == "Vigente"
    assert anular(caja, uno).status_code == 201 and anular(caja, entrega).status_code == 201
    assert caja.dato("GET", ruta)["estado"] == "Aprobado"
    assert caja.dato("POST", ruta + "/entrega", json={"forma": "efectivo"})["estado"] == "Vigente"


def test_rep_01_libro_diario_json_pdf_excel(caja):
    caja.cuenta(caja.socio())
    datos = libro(caja)
    assert datos["total_debe"] == datos["total_haber"] == 100
    pdf = caja.pedir("GET", "/reportes/libro-diario/pdf" + RANGO, CONTADOR, espera=200)
    assert pdf.content.startswith(b"%PDF")
    excel = caja.pedir("GET", "/reportes/libro-diario/excel" + RANGO, CONTADOR, espera=200)
    ultima = [c.value for c in list(load_workbook(BytesIO(excel.content)).active.rows)[-1]]
    assert ultima[-3:] == ["Total", 100, 100]
    caja.error(400, "GET", "/reportes/libro-diario?desde=2026-02-01&hasta=2026-01-01", CONTADOR)
    caja.error(403, "GET", "/reportes/libro-diario" + RANGO, "Cajero")


def test_rep_02_historial(caja):
    cuenta = caja.cuenta(caja.socio())
    caja.dato("POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 30})
    datos = caja.dato("GET", f"/reportes/historial-ahorros?cedula={CEDULA}&cuenta={cuenta}", "Gerente")
    assert [(m["tipo"], m["monto"], m["saldo"]) for m in datos["movimientos"]] == [
        ("Depósito", 100, 100), ("Retiro", 30, 70)]
    caja.error(404, "GET", f"/reportes/historial-ahorros?cedula=0926687856&cuenta={cuenta}", "Gerente")


def test_rep_03_cartera(caja, avanzar):
    caja.cuenta(caja.socio())
    credito = caja.credito_vigente()
    caja.solicitud()
    avanzar((date.fromisoformat(credito["cuotas"][0]["fecha_vencimiento"]) - date.today()).days + 5)
    assert len(caja.dato("GET", "/reportes/cartera-creditos", "Gerente")["creditos"]) == 2
    datos = caja.dato("GET", "/reportes/cartera-creditos?estado=Vigente", "Gerente")
    fila = datos["creditos"][0]
    assert (fila["saldo_capital"], fila["cuotas_vencidas"], fila["dias_mora"]) == (200, 1, 5)


def test_rep_04_resumen_sin_anuladas(caja):
    caja.socio()
    tipo = caja.tipo()
    cuerpo = {"cedula": CEDULA, "tipo_aportacion_id": tipo["id"]}
    caja.dato("POST", "/aportaciones/depositos", json=cuerpo)
    anulada = caja.dato("POST", "/aportaciones/depositos", json=cuerpo | {"monto": 50})
    anular(caja, anulada["transaccion_id"])
    datos = caja.dato("GET", "/reportes/resumen-aportaciones", "Gerente")
    assert datos["por_tipo"] == [{"tipo": "Aportación mensual", "cantidad": 1, "total": 20}]
    assert (datos["por_socio"][0]["depositado"], datos["por_socio"][0]["saldo"]) == (20, 20)


def test_rnf_07_respaldo_diario_y_retencion(caja, avanzar):
    caja.socio()
    primero = tareas_diarias.respaldar()
    assert primero.exists() and primero.stat().st_size > 0
    avanzar(31)
    segundo = tareas_diarias.respaldar()
    assert segundo.exists() and not primero.exists()


def test_swagger_documenta_los_servicios(caja):
    esquema = caja.http.get("/openapi.json").json()
    operaciones = [o for ruta in esquema["paths"].values() for o in ruta.values()]
    assert len(operaciones) > 35 and all(o.get("summary") for o in operaciones)
    assert all("422" not in o["responses"] for o in operaciones)
    assert caja.http.get("/docs").status_code == 200
