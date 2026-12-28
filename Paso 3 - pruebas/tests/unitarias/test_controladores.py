"""Cada ruta exige su permiso exacto y entrega los datos correctos al servicio."""
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from app.controllers.dependencias import usuario_actual
from app.core.database import get_db
from app.core.errors import NoEncontrado
from app.main import app
from app.models import Perfil, Permiso, Usuario
from app.models.tipos import EstadoCredito, Modulo, Operacion
from app.services.ahorros import AhorroService
from app.services.anulacion import AnulacionService
from app.services.contabilidad import ContabilidadService
from app.services.creditos import CreditoService
from app.services.reportes import ReporteService
from app.services.seguridad import ParametroService, SeguridadService
from app.services.socios import SocioService

CEDULA, CUENTA, HOY = "1710034065", "1000000001", date(2026, 12, 27)
CONF, SOC, APO, CRE, CONT, REP = Modulo
VER, CREAR, EDITAR, ANULAR = Operacion
SOCIO = {"nombres": "Ana", "apellidos": "Loor", "telefono": "0991234567"}
TIPO = {"nombre": "Mensual", "monto": 20, "periodicidad": "mensual"}
USUARIO = {"nombres": "Ana", "correo": "ana@correo.com", "perfil_id": 1}
CONTABLE = {"nombre": "Bancos", "acepta_movimientos": True}
RANGO = f"desde={HOY}&hasta={HOY}"

# ruta, cuerpo, permiso, método del servicio y argumentos simples que debe recibir
RUTAS = [
    ("GET /usuarios", None, (CONF, VER), (SeguridadService, "listar_usuarios"), ()),
    ("POST /usuarios", USUARIO | {"cedula": CEDULA, "clave": "Segura2026*"}, (CONF, CREAR), (SeguridadService, "crear_usuario"), ()),
    ("PUT /usuarios/7", USUARIO, (CONF, EDITAR), (SeguridadService, "editar_usuario"), (7,)),
    ("PATCH /usuarios/7/estado", {"activo": False}, (CONF, EDITAR), (SeguridadService, "cambiar_estado"), (7, False)),
    ("GET /perfiles", None, (CONF, VER), (SeguridadService, "listar_perfiles"), ()),
    ("POST /perfiles", {"nombre": "Auditor", "permisos": []}, (CONF, CREAR), (SeguridadService, "crear_perfil"), ()),
    ("PUT /perfiles/3/permisos", {"permisos": []}, (CONF, EDITAR), (SeguridadService, "cambiar_permisos"), (3, [])),
    ("GET /parametros", None, (CONF, VER), (ParametroService, "listar"), ()),
    ("GET /parametros/bitacora?clave=tasa_mora", None, (CONF, VER), (ParametroService, "ver_bitacora"), ("tasa_mora",)),
    ("PUT /parametros/tasa_mora", {"valor": "20"}, (CONF, EDITAR), (ParametroService, "cambiar"), ("tasa_mora", "20")),
    ("POST /tokens-consulta", {"aplicacion": "App"}, (CONF, CREAR), (SeguridadService, "token_consulta"), ("App",)),
    (f"GET /socios?cedula={CEDULA}&limite=10&desde=5", None, (SOC, VER), (SocioService, "buscar"), (CEDULA, None, 10, 5)),
    ("POST /socios", SOCIO | {"cedula": CEDULA}, (SOC, CREAR), (SocioService, "registrar"), ()),
    ("GET /socios/4", None, (SOC, VER), (SocioService, "obtener"), (4,)),
    ("PUT /socios/4", SOCIO, (SOC, EDITAR), (SocioService, "editar"), (4,)),
    ("PATCH /socios/4/estado", {"activo": False}, (SOC, EDITAR), (SocioService, "cambiar_estado"), (4, False)),
    ("POST /socios/4/cuentas-ahorro", {"deposito_inicial": 10}, (SOC, CREAR), (SocioService, "abrir_cuenta_ahorro"), (4,)),
    ("POST /ahorros/depositos", {"numero_cuenta": CUENTA, "monto": 5}, (APO, CREAR), (AhorroService, "depositar"), ()),
    ("POST /ahorros/retiros", {"numero_cuenta": CUENTA, "monto": 5}, (APO, CREAR), (AhorroService, "retirar"), ()),
    ("POST /aportaciones/depositos", {"cedula": CEDULA, "tipo_aportacion_id": 1}, (APO, CREAR), (AhorroService, "depositar_aportacion"), ()),
    ("POST /aportaciones/retiros", {"cedula": CEDULA, "monto": 5}, (APO, CREAR), (AhorroService, "retirar_aportacion"), ()),
    ("GET /tipos-aportacion", None, (APO, VER), (AhorroService, "listar_tipos"), ()),
    ("POST /tipos-aportacion", TIPO, (APO, EDITAR), (AhorroService, "crear_tipo"), ()),
    ("PUT /tipos-aportacion/2", TIPO, (APO, EDITAR), (AhorroService, "editar_tipo"), (2,)),
    ("DELETE /tipos-aportacion/2", None, (APO, EDITAR), (AhorroService, "eliminar_tipo"), (2,)),
    (f"GET /creditos?estado=EnMora&cedula={CEDULA}", None, (CRE, VER), (CreditoService, "listar"), (EstadoCredito.EN_MORA, CEDULA)),
    ("POST /creditos", {"cedula": CEDULA, "monto": 50, "plazo_meses": 3, "destino": "x"}, (CRE, CREAR), (CreditoService, "solicitar"), ()),
    ("POST /creditos/actualizar-estados", None, (CRE, EDITAR), (CreditoService, "actualizar_estados"), ()),
    ("GET /creditos/5", None, (CRE, VER), (CreditoService, "obtener"), (5,)),
    ("POST /creditos/5/resolucion", {"aprobar": True, "observacion": "ok"}, (CRE, CREAR), (CreditoService, "resolver"), (5,)),
    ("POST /creditos/5/entrega", {"forma": "efectivo"}, (CRE, EDITAR), (CreditoService, "entregar"), (5,)),
    ("GET /creditos/5/proximo-pago", None, (CRE, VER), (CreditoService, "proximo_pago"), (5,)),
    ("POST /creditos/5/pagos", {"monto": 5}, (CRE, EDITAR), (CreditoService, "pagar"), (5,)),
    ("GET /cuentas-contables", None, (CONT, VER), (ContabilidadService, "listar_cuentas"), ()),
    ("POST /cuentas-contables", CONTABLE | {"codigo": "1.1.02", "tipo": "activo"}, (CONT, CREAR), (ContabilidadService, "crear_cuenta"), ()),
    ("PUT /cuentas-contables/8", CONTABLE, (CONT, EDITAR), (ContabilidadService, "editar_cuenta"), (8,)),
    ("DELETE /cuentas-contables/8", None, (CONT, EDITAR), (ContabilidadService, "eliminar_cuenta"), (8,)),
    ("GET /transacciones?limite=20&desde=40", None, (CONT, VER), (ContabilidadService, "listar_transacciones"), (20, 40)),
    ("GET /transacciones/9", None, (CONT, VER), (ContabilidadService, "obtener_transaccion"), (9,)),
    ("POST /transacciones/9/anulacion", {"motivo": "Error"}, (CONT, ANULAR), (AnulacionService, "anular"), (9, "Error")),
    (f"GET /reportes/libro-diario?{RANGO}", None, (REP, VER), (ReporteService, "libro_diario"), (HOY, HOY)),
    (f"GET /reportes/libro-diario/pdf?{RANGO}", None, (REP, VER), (ReporteService, "libro_diario_pdf"), (HOY, HOY)),
    (f"GET /reportes/libro-diario/excel?{RANGO}", None, (REP, VER), (ReporteService, "libro_diario_excel"), (HOY, HOY)),
    (f"GET /reportes/historial-ahorros?cedula={CEDULA}&cuenta={CUENTA}&hasta={HOY}", None, (REP, VER),
     (ReporteService, "historial_ahorros"), (CEDULA, CUENTA, None, HOY)),
    ("GET /reportes/cartera-creditos?estado=Vigente", None, (REP, VER), (ReporteService, "cartera"), (EstadoCredito.VIGENTE,)),
    ("GET /reportes/resumen-aportaciones", None, (REP, VER), (ReporteService, "resumen_aportaciones"), ()),
]
TODOS = {(m, o) for m in Modulo for o in Operacion}


@pytest.fixture
def pedir():
    """pedir(ruta, cuerpo, permisos) llama a la API sin base de datos ni inicio de sesión."""
    cliente = TestClient(app)
    app.dependency_overrides[get_db] = lambda: Mock()

    def _pedir(ruta, cuerpo=None, permisos=TODOS):
        perfil = Perfil(nombre="Prueba", permisos=[Permiso(modulo=m, operacion=o) for m, o in permisos])
        app.dependency_overrides[usuario_actual] = lambda: Usuario(id=1, perfil=perfil)
        metodo, url = ruta.split(" ", 1)
        return cliente.request(metodo, "/api/v1" + url, json=cuerpo)

    yield _pedir
    app.dependency_overrides.clear()


@pytest.mark.parametrize("ruta, cuerpo, permiso, servicio, argumentos", RUTAS, ids=[r[0].split("?")[0] for r in RUTAS])
def test_ruta(pedir, ruta, cuerpo, permiso, servicio, argumentos):
    with patch.object(*servicio, side_effect=NoEncontrado("aviso del servicio")) as metodo:
        # Con todos los permisos menos el necesario, no llega al servicio.
        assert pedir(ruta, cuerpo, TODOS - {permiso}).status_code == 403
        metodo.assert_not_called()
        # Solo con el necesario, llega con sus datos, y el error vuelve como 404.
        respuesta = pedir(ruta, cuerpo, {permiso})
    assert respuesta.status_code == 404
    assert respuesta.json()["errors"][0]["mensaje"] == "aviso del servicio"
    recibidos = metodo.call_args.args
    assert recibidos[:len(argumentos)] == argumentos


def test_no_falta_ninguna_ruta_en_la_tabla():
    """Si alguien agrega una ruta nueva sin probar su permiso, esta prueba falla."""
    total = sum(len(metodos) for metodos in app.openapi()["paths"].values())
    sin_perfil = 3  # iniciar sesión, ver mi usuario y el servicio web de consulta
    assert total == len(RUTAS) + sin_perfil


def test_el_cuerpo_llega_convertido_a_decimal(pedir):
    with patch.object(AhorroService, "retirar", side_effect=NoEncontrado("x")) as retirar:
        pedir("POST /ahorros/retiros", {"numero_cuenta": CUENTA, "monto": 30.10, "referencia": "R1"})
    datos = retirar.call_args.args[0]
    assert (datos.numero_cuenta, datos.monto, datos.referencia) == (CUENTA, Decimal("30.10"), "R1")


@pytest.mark.parametrize("cuerpo, campo", [
    ({"numero_cuenta": CUENTA, "monto": 0}, "monto"), ({"numero_cuenta": CUENTA, "monto": 1.005}, "monto"),
    ({"numero_cuenta": "123", "monto": 5}, "numero_cuenta"), ({"monto": 5}, "numero_cuenta"),
    ({"numero_cuenta": CUENTA, "monto": 5, "saldo": 999}, "saldo"),
])
def test_datos_invalidos_responden_400_sin_llegar_al_servicio(pedir, cuerpo, campo):
    with patch.object(AhorroService, "retirar") as retirar:
        respuesta = pedir("POST /ahorros/retiros", cuerpo)
    assert (respuesta.status_code, respuesta.json()["errors"][0]["campo"]) == (400, campo)
    retirar.assert_not_called()


def test_descarga_de_archivos(pedir):
    with patch.object(ReporteService, "libro_diario_pdf", return_value=b"%PDF-1"):
        respuesta = pedir(f"GET /reportes/libro-diario/pdf?{RANGO}")
    assert (respuesta.content, respuesta.headers["content-type"]) == (b"%PDF-1", "application/pdf")
    assert f'filename="libro_diario_{HOY}_{HOY}.pdf"' in respuesta.headers["content-disposition"]
