"""Cada prueba usa una base SQLite temporal y vacía."""
import os
import tempfile
from datetime import datetime, timedelta

_carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{_carpeta.name}/pruebas.db"
os.environ["CARPETA_RESPALDOS"] = f"{_carpeta.name}/respaldos"
os.environ["TAREAS_DIARIAS"] = "0"
os.environ["SECRET_KEY"] = "clave-solo-para-las-pruebas-automaticas"

import bcrypt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.catalogos import preparar_base  # noqa: E402
from app.core import reloj  # noqa: E402
from app.core.database import Base, SesionEscritura, engine  # noqa: E402
from app.demo import CLAVE, USUARIOS  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Usuario  # noqa: E402
from app.repositories.seguridad import PerfilRepository  # noqa: E402

API = "/api/v1"
CEDULA = "1710034065"
HASH_DEMO = bcrypt.hashpw(CLAVE.encode(), bcrypt.gensalt(4)).decode()  # 4 rondas: pruebas rápidas


class Caja:
    """Atajos para escribir pruebas cortas. Cada llamada indica qué perfil la hace."""

    def __init__(self, cliente: TestClient):
        self.http = cliente
        self.tokens = {}

    def pedir(self, metodo, ruta, perfil="Cajero", espera=None, **kwargs):
        if perfil and perfil not in self.tokens:
            cedula = next(c for c, p in USUARIOS if p == perfil)
            r = self.http.post(f"{API}/auth/login", data={"username": cedula, "password": CLAVE})
            self.tokens[perfil] = r.json()["access_token"]
        cabeceras = {"Authorization": f"Bearer {self.tokens[perfil]}"} if perfil else {}
        r = self.http.request(metodo, API + ruta, headers=cabeceras, **kwargs)
        if espera is not None:
            assert r.status_code == espera, r.text
        return r

    def dato(self, metodo, ruta, perfil="Cajero", **kwargs):
        r = self.pedir(metodo, ruta, perfil, **kwargs)
        assert r.status_code in (200, 201), r.text
        return r.json()["data"][0]

    def error(self, codigo, metodo, ruta, perfil="Cajero", **kwargs):
        return self.pedir(metodo, ruta, perfil, espera=codigo, **kwargs).json()["errors"][0]

    def socio(self, cedula=CEDULA, apellidos="Pérez Loor"):
        return self.dato("POST", "/socios", json={
            "cedula": cedula, "nombres": "María", "apellidos": apellidos, "telefono": "0991234567"})

    def cuenta(self, socio, monto=100):
        return self.dato("POST", f"/socios/{socio['id']}/cuentas-ahorro", json={"deposito_inicial": monto})["cuenta"]

    def saldo(self, socio, numero):
        cuentas = self.dato("GET", f"/socios/{socio['id']}")["cuentas"]
        return next(c["saldo"] for c in cuentas if c["numero"] == numero)

    def tipo(self, nombre="Aportación mensual", monto=20):
        return self.dato("POST", "/tipos-aportacion", "Administrador", json={
            "nombre": nombre, "monto": monto, "periodicidad": "mensual", "obligatoria": True})

    def solicitud(self, monto=200, plazo=3, cedula=CEDULA):
        return self.dato("POST", "/creditos", json={
            "cedula": cedula, "monto": monto, "plazo_meses": plazo, "destino": "Negocio"})

    def aprobar(self, credito, aprobar=True):
        return self.dato("POST", f"/creditos/{credito['id']}/resolucion", "Analista de crédito",
                         json={"aprobar": aprobar, "observacion": "Revisado"})

    def credito_vigente(self, **kwargs):
        credito = self.solicitud(**kwargs)
        self.aprobar(credito)
        return self.dato("POST", f"/creditos/{credito['id']}/entrega", json={"forma": "efectivo"})

    def pagar(self, credito):
        total = self.dato("GET", f"/creditos/{credito['id']}/proximo-pago")["total"]
        return self.dato("POST", f"/creditos/{credito['id']}/pagos", json={"monto": total})


@pytest.fixture
def caja():
    Base.metadata.drop_all(engine)
    preparar_base()
    with SesionEscritura() as db:
        for cedula, perfil in USUARIOS:
            db.add(Usuario(cedula=cedula, nombres=f"{perfil} Demo", correo="demo@demo.com",
                           clave_hash=HASH_DEMO, perfil=PerfilRepository(db).por_nombre(perfil)))
        db.commit()
    with TestClient(app) as cliente:
        yield Caja(cliente)


@pytest.fixture
def avanzar(monkeypatch):
    """avanzar(dias) mueve el reloj del sistema hacia adelante."""
    def _avanzar(dias):
        momento = datetime.now() + timedelta(days=dias)
        monkeypatch.setattr(reloj, "ahora", lambda: momento)
    return _avanzar
