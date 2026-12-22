from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from app.models import AsientoContable, CuentaContable, DetalleAsiento, Transaccion
from app.repositories.base import Repositorio


class CuentaContableRepository(Repositorio[CuentaContable]):
    modelo = CuentaContable

    def listar(self) -> list[CuentaContable]:
        return list(self.db.scalars(select(CuentaContable).order_by(CuentaContable.codigo)))

    def por_codigo(self, codigo: str) -> CuentaContable | None:
        return self._uno(CuentaContable.codigo == codigo)

    def tiene_movimientos(self, id_: int) -> bool:
        return self.db.scalar(
            select(DetalleAsiento.id).where(DetalleAsiento.cuenta_contable_id == id_).limit(1)
        ) is not None

    def tiene_hijas(self, id_: int) -> bool:
        return self.db.scalar(select(CuentaContable.id).where(CuentaContable.padre_id == id_).limit(1)) is not None


class TransaccionRepository(Repositorio[Transaccion]):
    modelo = Transaccion

    def recientes(self, limite: int, desde: int) -> list[Transaccion]:
        return list(self.db.scalars(
            select(Transaccion).options(joinedload(Transaccion.usuario))
            .order_by(Transaccion.id.desc()).limit(limite).offset(desde)
        ))


class AsientoRepository(Repositorio[AsientoContable]):
    modelo = AsientoContable

    def entre_fechas(self, desde: date, hasta: date) -> list[AsientoContable]:
        return list(self.db.scalars(
            select(AsientoContable)
            .where(AsientoContable.fecha.between(desde, hasta))
            .options(
                joinedload(AsientoContable.transaccion),
                selectinload(AsientoContable.detalles).joinedload(DetalleAsiento.cuenta_contable),
            )
            .order_by(AsientoContable.id)
        ))
