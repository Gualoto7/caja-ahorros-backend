"""Diario, asientos automáticos y plan de cuentas (RF-ING-01 a 03, RF-CFG-04 y 05)."""
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import reloj
from app.core.errors import ErrorContabilizacion, NoEncontrado, ReglaIncumplida
from app.models import AsientoContable, CuentaContable, DetalleAsiento, Transaccion, Usuario
from app.models.tipos import EstadoTransaccion, TipoTransaccion
from app.repositories.contabilidad import AsientoRepository, CuentaContableRepository, TransaccionRepository
from app.schemas.contabilidad import CuentaContableEditar, CuentaContableIn

CAJA = "1.1.01"
CARTERA = "1.2.01"
DEPOSITOS_AHORRO = "2.1.01"
APORTES_SOCIOS = "3.1.01"
INTERES_CREDITOS = "4.1.01"
INTERES_MORA = "4.1.02"

# Cuentas (debe, haber) definidas para cada tipo de transacción (RF-ING-02).
# El pago de cuota no está aquí porque reparte el haber en varias cuentas.
CUENTAS_POR_TIPO = {
    TipoTransaccion.DEPOSITO_AHORRO: (CAJA, DEPOSITOS_AHORRO),
    TipoTransaccion.RETIRO_AHORRO: (DEPOSITOS_AHORRO, CAJA),
    TipoTransaccion.DEPOSITO_APORTACION: (CAJA, APORTES_SOCIOS),
    TipoTransaccion.RETIRO_APORTACION: (APORTES_SOCIOS, CAJA),
    TipoTransaccion.ENTREGA_CUENTA: (CARTERA, DEPOSITOS_AHORRO),
    TipoTransaccion.ENTREGA_EFECTIVO: (CARTERA, CAJA),
}

CERO = Decimal("0.00")
Partida = tuple[str, Decimal, Decimal]  # código de cuenta, debe, haber


class ContabilidadService:
    def __init__(self, db: Session):
        self.db = db
        self.cuentas = CuentaContableRepository(db)
        self.transacciones = TransaccionRepository(db)
        self.asientos = AsientoRepository(db)

    def registrar(
        self, tipo: TipoTransaccion, monto: Decimal, referencia: str, usuario: Usuario,
        partidas: list[Partida] | None = None,
    ) -> Transaccion:
        """Registra la transacción y su asiento.

        No hace commit: quien la llama confirma saldo, movimiento y asiento
        juntos, o no confirma nada (AD-03, RF-ING-03).
        """
        if partidas is None:
            debe, haber = CUENTAS_POR_TIPO[tipo]
            partidas = [(debe, monto, CERO), (haber, CERO, monto)]
        momento = reloj.ahora()
        transaccion = self.transacciones.guardar(Transaccion(
            fecha_hora=momento, tipo=tipo, monto=monto, referencia=referencia,
            usuario=usuario, estado=EstadoTransaccion.EN_PROCESO,
        ))
        asiento = AsientoContable(
            transaccion=transaccion, fecha=momento.date(), descripcion=f"{tipo}: {referencia}",
            detalles=[
                DetalleAsiento(cuenta_contable=self._cuenta_movimiento(codigo), debe=debe, haber=haber)
                for codigo, debe, haber in partidas if debe or haber
            ],
        )
        if not asiento.esta_cuadrado():
            raise ErrorContabilizacion("El asiento no cuadra: la operación fue revertida")
        self.asientos.guardar(asiento)
        transaccion.estado = EstadoTransaccion.CONTABILIZADA
        return transaccion

    def _cuenta_movimiento(self, codigo: str) -> CuentaContable:
        cuenta = self.cuentas.por_codigo(codigo)
        if cuenta is None or not cuenta.activa or not cuenta.acepta_movimientos:
            raise ErrorContabilizacion(
                f"La cuenta contable {codigo} no existe, está inactiva o no acepta movimientos. "
                "La operación fue revertida"
            )
        return cuenta

    def listar_transacciones(self, limite: int, desde: int) -> list[Transaccion]:
        return self.transacciones.recientes(limite, desde)

    def obtener_transaccion(self, id_: int) -> Transaccion:
        transaccion = self.transacciones.obtener(id_)
        if transaccion is None:
            raise NoEncontrado("La transacción no existe")
        return transaccion

    # --- Plan de cuentas ---
    def listar_cuentas(self) -> list[CuentaContable]:
        return self.cuentas.listar()

    def crear_cuenta(self, datos: CuentaContableIn) -> CuentaContable:
        if self.cuentas.por_codigo(datos.codigo):
            raise ReglaIncumplida("Ya existe una cuenta con ese código", "codigo")
        if datos.padre_id is not None:
            padre = self._cuenta(datos.padre_id)
            if padre.acepta_movimientos:
                raise ReglaIncumplida("La cuenta padre acepta movimientos y no puede tener hijas", "padre_id")
            if padre.tipo != datos.tipo:
                raise ReglaIncumplida("La cuenta debe ser del mismo tipo que su padre", "tipo")
            if not datos.codigo.startswith(padre.codigo + "."):
                raise ReglaIncumplida(f"El código debe empezar con {padre.codigo}.", "codigo")
        cuenta = self.cuentas.guardar(CuentaContable(**datos.model_dump()))
        self.db.commit()
        return cuenta

    def editar_cuenta(self, id_: int, datos: CuentaContableEditar) -> CuentaContable:
        cuenta = self._cuenta(id_)
        if datos.acepta_movimientos and self.cuentas.tiene_hijas(id_):
            raise ReglaIncumplida("Una cuenta con hijas no puede aceptar movimientos", "acepta_movimientos")
        cuenta.nombre = datos.nombre
        cuenta.acepta_movimientos = datos.acepta_movimientos
        cuenta.activa = datos.activa
        self.db.commit()
        return cuenta

    def eliminar_cuenta(self, id_: int) -> None:
        cuenta = self._cuenta(id_)
        if self.cuentas.tiene_movimientos(id_):
            raise ReglaIncumplida("La cuenta tiene movimientos: solo se puede inactivar")
        if self.cuentas.tiene_hijas(id_):
            raise ReglaIncumplida("La cuenta tiene cuentas hijas")
        self.cuentas.eliminar(cuenta)
        self.db.commit()

    def _cuenta(self, id_: int) -> CuentaContable:
        cuenta = self.cuentas.obtener(id_)
        if cuenta is None:
            raise NoEncontrado("La cuenta contable no existe")
        return cuenta
