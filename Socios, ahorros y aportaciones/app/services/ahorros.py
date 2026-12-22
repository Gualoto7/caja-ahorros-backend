"""Depósitos, retiros, aportaciones y consulta externa (RF-APO-01 a 06)."""
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.errors import NoEncontrado, ReglaIncumplida
from app.models import Cuenta, CuentaAhorro, Movimiento, Socio, TipoAportacion, Transaccion, Usuario
from app.models.tipos import TipoMovimiento, TipoTransaccion
from app.repositories.creditos import CreditoRepository
from app.repositories.socios import (
    CuentaRepository, MovimientoRepository, SocioRepository, TipoAportacionRepository,
)
from app.schemas.socios import (
    ComprobanteOut, ConsultaOut, DepositoAportacionIn, MovimientoOut, OperacionAhorroIn,
    RetiroAportacionIn, TipoAportacionIn,
)
from app.services.contabilidad import ContabilidadService


def exigir_activo(socio: Socio) -> None:
    if not socio.activo:
        raise ReglaIncumplida("El socio está inactivo y no puede realizar nuevas operaciones")


def crear_comprobante(movimiento: Movimiento) -> ComprobanteOut:
    transaccion = movimiento.transaccion
    return ComprobanteOut(
        comprobante=transaccion.comprobante, transaccion_id=transaccion.id,
        fecha_hora=transaccion.fecha_hora, tipo=transaccion.tipo, cuenta=movimiento.cuenta.numero,
        monto=movimiento.monto, saldo_posterior=movimiento.saldo_posterior,
        usuario=transaccion.usuario.nombres,
    )


class AhorroService:
    def __init__(self, db: Session):
        self.db = db
        self.cuentas = CuentaRepository(db)
        self.socios = SocioRepository(db)
        self.movimientos = MovimientoRepository(db)
        self.tipos = TipoAportacionRepository(db)
        self.creditos = CreditoRepository(db)
        self.contabilidad = ContabilidadService(db)

    # --- Ahorros ---
    def depositar(self, datos: OperacionAhorroIn, usuario: Usuario) -> ComprobanteOut:
        cuenta = self._cuenta_ahorro(datos.numero_cuenta)
        exigir_activo(cuenta.socio)
        movimiento = self.ingresar(
            cuenta, datos.monto, TipoTransaccion.DEPOSITO_AHORRO, datos.referencia, usuario
        )
        self.db.commit()
        return crear_comprobante(movimiento)

    def retirar(self, datos: OperacionAhorroIn, usuario: Usuario) -> ComprobanteOut:
        """Sigue el diagrama de secuencia de la figura 9 de la SDD."""
        cuenta = self._cuenta_ahorro(datos.numero_cuenta)
        exigir_activo(cuenta.socio)
        movimiento = self._egresar(
            cuenta, datos.monto, TipoTransaccion.RETIRO_AHORRO, datos.referencia, usuario
        )
        self.db.commit()
        return crear_comprobante(movimiento)

    # --- Aportaciones ---
    def depositar_aportacion(self, datos: DepositoAportacionIn, usuario: Usuario) -> ComprobanteOut:
        socio = self._socio(datos.cedula)
        exigir_activo(socio)
        tipo = self._tipo(datos.tipo_aportacion_id)
        movimiento = self.ingresar(
            self._cuenta_aportaciones(socio), datos.monto or tipo.monto,
            TipoTransaccion.DEPOSITO_APORTACION, datos.referencia, usuario, tipo,
        )
        self.db.commit()
        return crear_comprobante(movimiento)

    def retirar_aportacion(self, datos: RetiroAportacionIn, usuario: Usuario) -> ComprobanteOut:
        socio = self._socio(datos.cedula)
        if socio.activo:
            raise ReglaIncumplida("Solo un socio inactivo puede retirar sus aportaciones")
        if self.creditos.tiene_vigentes(socio.id):
            raise ReglaIncumplida("El socio tiene créditos vigentes y no puede retirar aportaciones")
        movimiento = self._egresar(
            self._cuenta_aportaciones(socio), datos.monto,
            TipoTransaccion.RETIRO_APORTACION, datos.referencia, usuario,
        )
        self.db.commit()
        return crear_comprobante(movimiento)

    # --- Operaciones base: no confirman, para poder combinarse con otras ---
    def ingresar(
        self, cuenta: Cuenta, monto: Decimal, tipo: TipoTransaccion, referencia: str,
        usuario: Usuario, tipo_aportacion: TipoAportacion | None = None,
        tipo_movimiento: TipoMovimiento = TipoMovimiento.DEPOSITO,
    ) -> Movimiento:
        cuenta.depositar(monto)
        transaccion = self.contabilidad.registrar(tipo, monto, referencia or f"Cuenta {cuenta.numero}", usuario)
        return self.anotar(cuenta, transaccion, tipo_movimiento, tipo_aportacion)

    def _egresar(
        self, cuenta: Cuenta, monto: Decimal, tipo: TipoTransaccion, referencia: str, usuario: Usuario
    ) -> Movimiento:
        cuenta.retirar(monto)
        transaccion = self.contabilidad.registrar(tipo, monto, referencia or f"Cuenta {cuenta.numero}", usuario)
        return self.anotar(cuenta, transaccion, TipoMovimiento.RETIRO)

    def anotar(
        self, cuenta: Cuenta, transaccion: Transaccion, tipo: TipoMovimiento,
        tipo_aportacion: TipoAportacion | None = None,
    ) -> Movimiento:
        return self.movimientos.guardar(Movimiento(
            cuenta=cuenta, transaccion=transaccion, tipo=tipo, tipo_aportacion=tipo_aportacion,
            monto=transaccion.monto, saldo_posterior=cuenta.saldo,
        ))

    # --- Servicio web (figura 10 de la SDD) ---
    def consultar_resumen(self, cedula: str, numero: str) -> ConsultaOut:
        cuenta = self.cuentas.ahorro(numero)
        if cuenta is None or cuenta.socio.cedula != cedula:
            raise NoEncontrado("La cédula y la cuenta no corresponden")
        return ConsultaOut(
            cedula=cedula, cuenta=numero, saldo_actual=cuenta.saldo,
            movimientos=[MovimientoOut.model_validate(m) for m in self.movimientos.ultimos(cuenta.id, 3)],
        )

    # --- Tipos de aportación ---
    def listar_tipos(self) -> list[TipoAportacion]:
        return self.tipos.listar()

    def crear_tipo(self, datos: TipoAportacionIn) -> TipoAportacion:
        self._nombre_libre(datos.nombre)
        tipo = self.tipos.guardar(TipoAportacion(**datos.model_dump()))
        self.db.commit()
        return tipo

    def editar_tipo(self, id_: int, datos: TipoAportacionIn) -> TipoAportacion:
        tipo = self._tipo(id_)
        self._nombre_libre(datos.nombre, id_)
        for campo, valor in datos.model_dump().items():
            setattr(tipo, campo, valor)
        self.db.commit()
        return tipo

    def eliminar_tipo(self, id_: int) -> None:
        tipo = self._tipo(id_)
        if self.tipos.tiene_movimientos(id_):
            raise ReglaIncumplida("El tipo de aportación ya tiene depósitos y no se puede eliminar")
        self.tipos.eliminar(tipo)
        self.db.commit()

    # --- Búsquedas ---
    def _nombre_libre(self, nombre: str, propio: int | None = None) -> None:
        existente = self.tipos.por_nombre(nombre)
        if existente and existente.id != propio:
            raise ReglaIncumplida("Ya existe un tipo de aportación con ese nombre", "nombre")

    def _cuenta_ahorro(self, numero: str) -> CuentaAhorro:
        cuenta = self.cuentas.ahorro(numero, bloquear=True)
        if cuenta is None:
            raise NoEncontrado("La cuenta de ahorros no existe", "numero_cuenta")
        return cuenta

    def _cuenta_aportaciones(self, socio: Socio) -> Cuenta:
        cuenta = self.cuentas.aportaciones(socio.id, bloquear=True)
        if cuenta is None:
            raise NoEncontrado("El socio no tiene cuenta de aportaciones")
        return cuenta

    def _socio(self, cedula: str) -> Socio:
        socio = self.socios.por_cedula(cedula)
        if socio is None:
            raise NoEncontrado("El socio no existe", "cedula")
        return socio

    def _tipo(self, id_: int) -> TipoAportacion:
        tipo = self.tipos.obtener(id_)
        if tipo is None:
            raise NoEncontrado("El tipo de aportación no existe", "tipo_aportacion_id")
        return tipo
