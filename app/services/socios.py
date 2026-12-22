"""Registro de socios y apertura de cuentas (RF-SOC-01 a 06)."""
import secrets

from sqlalchemy.orm import Session

from app.core import reloj
from app.core.errors import NoEncontrado, ReglaIncumplida
from app.models import CuentaAhorro, CuentaAportaciones, Socio, Usuario
from app.models.tipos import TipoTransaccion
from app.repositories.socios import CuentaRepository, SocioRepository
from app.schemas.socios import ComprobanteOut, CuentaAhorroIn, SocioEditar, SocioIn
from app.services.ahorros import AhorroService, crear_comprobante, exigir_activo
from app.services.seguridad import ParametroService

PREFIJO_AHORRO = "1"
PREFIJO_APORTACIONES = "2"


class SocioService:
    def __init__(self, db: Session):
        self.db = db
        self.socios = SocioRepository(db)
        self.cuentas = CuentaRepository(db)
        self.parametros = ParametroService(db)
        self.ahorros = AhorroService(db)

    def registrar(self, datos: SocioIn) -> Socio:
        if self.socios.por_cedula(datos.cedula):
            raise ReglaIncumplida("Ya existe un socio con esa cédula", "cedula")
        socio = Socio(**datos.model_dump(exclude={"fecha_ingreso"}))
        socio.fecha_ingreso = datos.fecha_ingreso or reloj.hoy()
        socio.cuentas.append(CuentaAportaciones(  # RF-SOC-06
            numero=self._nuevo_numero(PREFIJO_APORTACIONES), fecha_apertura=reloj.hoy(),
        ))
        self.socios.guardar(socio)
        self.db.commit()
        return socio

    def buscar(self, cedula: str | None, apellidos: str | None, limite: int, desde: int) -> list[Socio]:
        return self.socios.buscar(cedula, apellidos, limite, desde)

    def obtener(self, id_: int) -> Socio:
        socio = self.socios.obtener(id_)
        if socio is None:
            raise NoEncontrado("El socio no existe")
        return socio

    def editar(self, id_: int, datos: SocioEditar) -> Socio:
        socio = self.obtener(id_)
        for campo, valor in datos.model_dump().items():
            setattr(socio, campo, valor)
        self.db.commit()
        return socio

    def cambiar_estado(self, id_: int, activo: bool) -> Socio:
        socio = self.obtener(id_)
        socio.activar() if activo else socio.inactivar()
        self.db.commit()
        return socio

    def abrir_cuenta_ahorro(self, id_: int, datos: CuentaAhorroIn, usuario: Usuario) -> ComprobanteOut:
        socio = self.obtener(id_)
        exigir_activo(socio)
        minimo = self.parametros.decimal("monto_minimo_apertura")
        if datos.deposito_inicial < minimo:
            raise ReglaIncumplida(f"El depósito inicial mínimo es {minimo:.2f}", "deposito_inicial")
        cuenta = CuentaAhorro(
            numero=self._nuevo_numero(PREFIJO_AHORRO), socio=socio, fecha_apertura=reloj.hoy(),
            tasa_interes=self.parametros.decimal("tasa_interes_ahorros"),
        )
        self.cuentas.guardar(cuenta)
        movimiento = self.ahorros.ingresar(
            cuenta, datos.deposito_inicial, TipoTransaccion.DEPOSITO_AHORRO,
            datos.referencia or f"Apertura de cuenta {cuenta.numero}", usuario,
        )
        self.db.commit()
        return crear_comprobante(movimiento)

    def _nuevo_numero(self, prefijo: str) -> str:
        while True:
            numero = f"{prefijo}{secrets.randbelow(10**9):09d}"
            if not self.cuentas.existe_numero(numero):
                return numero
