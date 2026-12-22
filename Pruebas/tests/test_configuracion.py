from tests.conftest import API, CLAVE

ADMIN = "Administrador"
NUEVO = {"cedula": "1710034065", "nombres": "Ana Torres", "correo": "ana@correo.com", "clave": "Segura2026*"}


def entrar(caja, cedula, clave):
    return caja.http.post(f"{API}/auth/login", data={"username": cedula, "password": clave})


def id_perfil(caja, nombre):
    return next(p["id"] for p in caja.pedir("GET", "/perfiles", ADMIN).json()["data"] if p["nombre"] == nombre)


def test_cfg_01_crear_editar_e_inactivar_usuario(caja):
    creado = caja.dato("POST", "/usuarios", ADMIN, json=NUEVO | {"perfil_id": id_perfil(caja, "Cajero")})
    assert "clave_hash" not in creado
    assert entrar(caja, NUEVO["cedula"], NUEVO["clave"]).status_code == 200
    editado = caja.dato("PUT", f"/usuarios/{creado['id']}", ADMIN, json={
        "nombres": "Ana T.", "correo": "ana@correo.com", "perfil_id": id_perfil(caja, "Gerente")})
    assert editado["perfil"]["nombre"] == "Gerente"
    caja.dato("PATCH", f"/usuarios/{creado['id']}/estado", ADMIN, json={"activo": False})
    assert entrar(caja, NUEVO["cedula"], NUEVO["clave"]).status_code == 403


def test_cfg_01_rechaza_usuario_repetido_y_datos_invalidos(caja):
    datos = NUEVO | {"perfil_id": id_perfil(caja, "Cajero")}
    caja.pedir("POST", "/usuarios", ADMIN, espera=201, json=datos)
    caja.error(409, "POST", "/usuarios", ADMIN, json=datos)
    assert caja.error(400, "POST", "/usuarios", ADMIN, json=datos | {"clave": "corta"})["campo"] == "clave"


def test_cfg_02_permisos_por_modulo_y_operacion(caja):
    caja.error(403, "GET", "/usuarios", "Cajero")
    caja.error(403, "POST", "/ahorros/depositos", "Gerente", json={"numero_cuenta": "1000000000", "monto": 5})
    caja.error(401, "GET", "/usuarios", None)


def test_cfg_02_crear_perfil_y_cambiar_permisos(caja):
    permisos = [{"modulo": "reportes", "operacion": "consultar"}]
    perfil = caja.dato("POST", "/perfiles", ADMIN, json={"nombre": "Auditor", "permisos": permisos})
    permisos.append({"modulo": "socios", "operacion": "consultar"})
    cambiado = caja.dato("PUT", f"/perfiles/{perfil['id']}/permisos", ADMIN, json={"permisos": permisos})
    assert len(cambiado["permisos"]) == 2
    caja.error(409, "PUT", f"/perfiles/{id_perfil(caja, ADMIN)}/permisos", ADMIN, json={"permisos": []})


def test_cfg_03_bloquea_al_quinto_intento_y_se_desbloquea(caja):
    cedula = "1700000019"
    for _ in range(5):
        assert entrar(caja, cedula, "incorrecta").status_code == 401
    assert entrar(caja, cedula, CLAVE).status_code == 403
    usuario = next(u for u in caja.pedir("GET", "/usuarios", ADMIN).json()["data"] if u["cedula"] == cedula)
    assert usuario["estado"] == "Bloqueado"
    caja.dato("PATCH", f"/usuarios/{usuario['id']}/estado", ADMIN, json={"activo": True})
    assert entrar(caja, cedula, CLAVE).status_code == 200


def test_cfg_03_un_acceso_correcto_reinicia_los_intentos(caja):
    for _ in range(2):
        for _ in range(4):
            entrar(caja, "1700000019", "incorrecta")
        assert entrar(caja, "1700000019", CLAVE).status_code == 200


def test_cfg_04_plan_de_cuentas_jerarquico(caja):
    cuentas = {c["codigo"]: c for c in caja.pedir("GET", "/cuentas-contables", "Contador").json()["data"]}
    nueva = {"codigo": "1.1.02", "nombre": "Bancos", "tipo": "activo", "acepta_movimientos": True,
             "padre_id": cuentas["1.1"]["id"]}
    assert caja.dato("POST", "/cuentas-contables", "Contador", json=nueva)["padre_id"] == cuentas["1.1"]["id"]
    caja.error(409, "POST", "/cuentas-contables", "Contador", json=nueva)
    caja.error(409, "POST", "/cuentas-contables", "Contador", json=nueva | {"codigo": "1.1.03", "tipo": "gasto"})


def test_cfg_05_no_elimina_cuenta_con_movimientos(caja):
    cuentas = {c["codigo"]: c for c in caja.pedir("GET", "/cuentas-contables", "Contador").json()["data"]}
    caja.cuenta(caja.socio())
    caja.error(409, "DELETE", f"/cuentas-contables/{cuentas['1.1.01']['id']}", "Contador")
    caja.pedir("DELETE", f"/cuentas-contables/{cuentas['4.1.02']['id']}", "Contador", espera=204)


def test_cfg_06_y_07_parametros_con_bitacora(caja):
    caja.dato("PUT", "/parametros/tasa_mora", ADMIN, json={"valor": "20"})
    registro = caja.dato("GET", "/parametros/bitacora", ADMIN)
    assert (registro["valor_anterior"], registro["valor_nuevo"]) == ("18.00", "20.00")
    assert registro["usuario"]["nombres"] == "Administrador Demo" and registro["fecha_hora"]
    for valor in ("-1", "abc", "NaN", "1.234"):
        caja.error(400, "PUT", "/parametros/tasa_mora", ADMIN, json={"valor": valor})
    caja.error(400, "PUT", "/parametros/plazo_maximo_meses", ADMIN, json={"valor": "12.5"})
    caja.error(404, "PUT", "/parametros/no_existe", ADMIN, json={"valor": "1"})
