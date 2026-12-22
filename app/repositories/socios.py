from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models import Cuenta, CuentaAhorro, CuentaAportaciones, Movimiento, Socio, TipoAportacion, Transaccion
from app.models.tipos import EstadoTransaccion, TipoMovimiento
from app.repositories.base import Repositorio


class SocioRepository(Repositorio[Socio]):
    modelo = Socio

    def por_cedula(self, cedula: str) -> Socio | None:
        return self._uno(Socio.cedula == cedula)

    def buscar(self, cedula: str | None, apellidos: str | None, limite: int, desde: int) -> list[Socio]:
        consulta = select(Socio).order_by(Socio.apellidos, Socio.nombres, Socio.id)
        if cedula:
            consulta = consulta.where(Socio.cedula == cedula)
        if apellidos:
            consulta = consulta.where(Socio.apellidos.icontains(apellidos, autoescape=True))
        return list(self.db.scalars(consulta.limit(limite).offset(desde)))


class CuentaRepository(Repositorio[Cuenta]):
    modelo = Cuenta

    def existe_numero(self, numero: str) -> bool:
        return self.db.scalar(select(Cuenta.id).where(Cuenta.numero == numero)) is not None

    def ahorro(self, numero: str, bloquear: bool = False) -> CuentaAhorro | None:
        """Con bloquear=True nadie más modifica la fila hasta confirmar."""
        consulta = select(CuentaAhorro).where(CuentaAhorro.numero == numero)
        return self.db.scalar(consulta.with_for_update() if bloquear else consulta)

    def aportaciones(self, socio_id: int, bloquear: bool = False) -> CuentaAportaciones | None:
        consulta = select(CuentaAportaciones).where(CuentaAportaciones.socio_id == socio_id)
        return self.db.scalar(consulta.with_for_update() if bloquear else consulta)

    def total_socio(self, socio_id: int) -> Decimal:
        """Ahorros más aportaciones (RF-CRE-02)."""
        saldos = self.db.scalars(select(Cuenta.saldo).where(Cuenta.socio_id == socio_id))
        return sum(saldos, Decimal("0.00"))


class TipoAportacionRepository(Repositorio[TipoAportacion]):
    modelo = TipoAportacion

    def por_nombre(self, nombre: str) -> TipoAportacion | None:
        return self._uno(TipoAportacion.nombre == nombre)

    def tiene_movimientos(self, id_: int) -> bool:
        return self.db.scalar(select(Movimiento.id).where(Movimiento.tipo_aportacion_id == id_).limit(1)) is not None


class MovimientoRepository(Repositorio[Movimiento]):
    modelo = Movimiento

    def por_transaccion(self, transaccion_id: int) -> Movimiento | None:
        return self._uno(Movimiento.transaccion_id == transaccion_id)

    def ultimos(self, cuenta_id: int, cantidad: int) -> list[Movimiento]:
        return list(self.db.scalars(
            select(Movimiento).options(joinedload(Movimiento.transaccion))
            .where(Movimiento.cuenta_id == cuenta_id).order_by(Movimiento.id.desc()).limit(cantidad)
        ))

    def historial(self, cuenta_id: int, desde: date | None, hasta: date | None) -> list[Movimiento]:
        consulta = (
            select(Movimiento).join(Movimiento.transaccion).options(joinedload(Movimiento.transaccion))
            .where(Movimiento.cuenta_id == cuenta_id).order_by(Movimiento.id)
        )
        if desde:
            consulta = consulta.where(Transaccion.fecha_hora >= datetime.combine(desde, time.min))
        if hasta:
            consulta = consulta.where(Transaccion.fecha_hora <= datetime.combine(hasta, time.max))
        return list(self.db.scalars(consulta))

    def _totales_aportaciones(self, tipo: TipoMovimiento, *grupo):
        """Totales de movimientos no anulados en cuentas de aportaciones."""
        return self.db.execute(
            select(*grupo, func.count(Movimiento.id), func.sum(Movimiento.monto))
            .select_from(Movimiento)
            .join(Movimiento.transaccion)
            .join(CuentaAportaciones, CuentaAportaciones.id == Movimiento.cuenta_id)
            .outerjoin(Movimiento.tipo_aportacion)
            .where(Movimiento.tipo == tipo, Transaccion.estado == EstadoTransaccion.CONTABILIZADA)
            .group_by(*grupo).order_by(*grupo)
        ).all()

    def aportaciones_por_tipo(self):
        return self._totales_aportaciones(TipoMovimiento.DEPOSITO, TipoAportacion.nombre)

    def aportaciones_por_socio(self, tipo: TipoMovimiento):
        return self._totales_aportaciones(tipo, CuentaAportaciones.socio_id)
