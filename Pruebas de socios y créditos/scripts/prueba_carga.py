"""Mide RNF-01 y RNF-02 con 5.000 socios y 20 usuarios a la vez.

Uso, desde la carpeta del proyecto:  python scripts/prueba_carga.py
Usa una base temporal: no toca los datos del proyecto.
"""
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
SOCIOS, USUARIOS_SIMULTANEOS, PETICIONES = 5000, 20, 2000


def con_verificador(base: str) -> str:
    from app.core.validadores import cedula_valida
    return next(base + str(d) for d in range(10) if cedula_valida(base + str(d)))


def cargar() -> list[tuple[str, str]]:
    from app.core import reloj
    from app.core.database import SesionEscritura
    from app.demo import cargar_demo
    from app.models import CuentaAhorro, CuentaAportaciones, Socio
    from app.models.tipos import TipoTransaccion
    from app.repositories.seguridad import UsuarioRepository
    from app.services.ahorros import AhorroService

    cargar_demo()
    datos = []
    with SesionEscritura() as db:
        cajero, ahorros = UsuarioRepository(db).por_cedula("1700000019"), AhorroService(db)
        for i in range(SOCIOS):
            cedula, numero = con_verificador(f"09{i:07d}"), f"1{i:09d}"
            cuenta = CuentaAhorro(numero=numero, fecha_apertura=reloj.hoy())
            aportes = CuentaAportaciones(numero=f"2{i:09d}", fecha_apertura=reloj.hoy())
            db.add(Socio(cedula=cedula, nombres=f"Nombre {i}", apellidos=f"Apellido {i}", telefono="0990000000",
                         fecha_ingreso=reloj.hoy(), cuentas=[cuenta, aportes]))
            db.flush()
            for _ in range(4):
                ahorros.ingresar(cuenta, Decimal(25), TipoTransaccion.DEPOSITO_AHORRO, "Carga", cajero)
            datos.append((cedula, numero))
        db.commit()
    return datos


def main() -> None:
    import httpx

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    datos = cargar()
    servidor = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(puerto), "--log-level", "warning"], cwd=RAIZ)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{puerto}/api/v1", timeout=30) as http:
            for _ in range(100):
                try:
                    http.get("/auth/yo")
                    break
                except httpx.ConnectError:
                    time.sleep(0.2)

            def token(cedula):
                r = http.post("/auth/login", data={"username": cedula, "password": "Caja2026*"})
                return {"Authorization": f"Bearer {r.json()['access_token']}"}

            admin, gerente = token("1700000001"), token("1700000043")
            r = http.post("/tokens-consulta", headers=admin, json={"aplicacion": "Carga"})
            externo = {"Authorization": f"Bearer {r.json()['data'][0]['token']}"}

            casos = {
                "Servicio web de consulta (RNF-02)": lambda c, n: ("/consulta", {"cedula": c, "cuenta": n}, externo),
                "Buscar socio y saldo (RNF-01)": lambda c, n: ("/socios", {"cedula": c}, gerente),
                "Buscar por apellido (RNF-01)": lambda c, n: ("/socios", {"apellidos": f"o {n[-3:]}"}, gerente),
                "Historial de movimientos (RNF-01)":
                    lambda c, n: ("/reportes/historial-ahorros", {"cedula": c, "cuenta": n}, gerente),
            }
            print(f"\n{SOCIOS} socios, {USUARIOS_SIMULTANEOS} usuarios simultáneos, {PETICIONES} peticiones por caso")
            for nombre, armar in casos.items():
                def medir(i, armar=armar):
                    ruta, parametros, cabeceras = armar(*datos[i * 7 % SOCIOS])
                    inicio = time.perf_counter()
                    http.get(ruta, params=parametros, headers=cabeceras).raise_for_status()
                    return time.perf_counter() - inicio
                with ThreadPoolExecutor(USUARIOS_SIMULTANEOS) as hilos:
                    tiempos = list(hilos.map(medir, range(PETICIONES)))
                print(f"  {nombre:<36} p95 = {statistics.quantiles(tiempos, n=20)[-1] * 1000:6.0f} ms")
    finally:
        servidor.terminate()
        servidor.wait()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
        os.environ |= {
            "DATABASE_URL": f"sqlite:///{Path(carpeta).as_posix()}/carga.db",
            "TAREAS_DIARIAS": "0", "PYTHONIOENCODING": "utf-8",
        }
        main()
        from app.core.database import engine
        engine.dispose()
