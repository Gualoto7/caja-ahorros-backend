"""Anulación por asiento de reverso (RF-ING-04, AD-06)."""
from sqlalchemy.orm import Session

from app.core import reloj
from app.core.errors import ReglaIncumplida, SinPermiso
from app.models import PagoCuota, Transaccion, Usuario
from app.models.tipos import (
    EstadoCredito, EstadoCuota, EstadoTransaccion, TipoMovimiento, TipoTransaccion,
)
from app.repositories.creditos import CreditoRepository, PagoCuotaRepository
from app.repositories.socios import MovimientoRepository
from app.services.ahorros import AhorroService
from app.services.contabilidad import ContabilidadService

PERFIL_CONTADOR = "Contador"
ENTREGAS = (TipoTransaccion.ENTREGA_CUENTA, TipoTransaccion.ENTREGA_EFECTIVO)


class AnulacionService:
    def __init__(self, db: Session):
        self.db = db
        self.contabilidad = ContabilidadService(db)
        self.ahorros = AhorroService(db)
        self.movimientos = MovimientoRepository(db)
        self.pagos = PagoCuotaRepository(db)
        self.creditos = CreditoRepository(db)

    def anular(self, id_: int, motivo: str, usuario: Usuario) -> Transaccion:
        """Devuelve la transacción de reverso. La original queda como Anulada."""
        if usuario.perfil.nombre != PERFIL_CONTADOR:
            raise SinPermiso("Solo un Contador puede autorizar la anulación")
        original = self.contabilidad.obtener_transaccion(id_)
        if original.estado != EstadoTransaccion.CONTABILIZADA:
            raise ReglaIncumplida("La transacción ya está anulada")
        if original.tipo == TipoTransaccion.REVERSO:
            raise ReglaIncumplida("Un reverso no se puede anular")

        if original.tipo in ENTREGAS:
            self._revertir_entrega(original)
        elif original.tipo == TipoTransaccion.PAGO_CUOTA:
            self._revertir_pago(self.pagos.por_transaccion(original.id))

        reverso = self.contabilidad.registrar(
            TipoTransaccion.REVERSO, original.monto,
            f"Anula {original.comprobante}. {motivo}", usuario,
            partidas=[(d.cuenta_contable.codigo, d.haber, d.debe) for d in original.asiento.detalles],
        )
        self._revertir_saldo(original, reverso)
        original.estado = EstadoTransaccion.ANULADA
        self.db.commit()
        return reverso

    def _revertir_saldo(self, original: Transaccion, reverso: Transaccion) -> None:
        movimiento = self.movimientos.por_transaccion(original.id)
        if movimiento is None:
            return
        cuenta = movimiento.cuenta
        if movimiento.tipo == TipoMovimiento.RETIRO:
            cuenta.depositar(movimiento.monto)
            tipo = TipoMovimiento.REVERSO_EGRESO
        else:
            cuenta.retirar(movimiento.monto)  # falla si el dinero ya se retiró
            tipo = TipoMovimiento.REVERSO_INGRESO
        self.ahorros.anotar(cuenta, reverso, tipo, movimiento.tipo_aportacion)

    def _revertir_pago(self, pago: PagoCuota) -> None:
        credito = pago.cuota.credito
        if any(c.estado == EstadoCuota.PAGADA and c.numero > pago.cuota.numero for c in credito.cuotas):
            raise ReglaIncumplida("Primero debe anular los pagos de las cuotas posteriores")
        pago.cuota.estado = EstadoCuota.PENDIENTE
        credito.actualizar_estado(reloj.hoy())

    def _revertir_entrega(self, original: Transaccion) -> None:
        credito = self.creditos.por_entrega(original.id)
        if any(c.estado == EstadoCuota.PAGADA for c in credito.cuotas):
            raise ReglaIncumplida("El crédito ya tiene cuotas pagadas: anule primero esos pagos")
        for cuota in credito.cuotas:
            cuota.estado = EstadoCuota.PENDIENTE
        credito.transaccion_entrega_id = None
        credito.estado = EstadoCredito.APROBADO  # queda listo para entregarse de nuevo
