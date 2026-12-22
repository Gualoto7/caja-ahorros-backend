from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from app.models import Credito, Cuota, PagoCuota
from app.models.tipos import EstadoCredito, EstadoCuota
from app.repositories.base import Repositorio

ENTREGADOS = (EstadoCredito.VIGENTE, EstadoCredito.EN_MORA)


class CreditoRepository(Repositorio[Credito]):
    modelo = Credito

    def bloqueado(self, id_: int) -> Credito | None:
        return self.db.scalar(select(Credito).where(Credito.id == id_).with_for_update())

    def por_entrega(self, transaccion_id: int) -> Credito | None:
        return self._uno(Credito.transaccion_entrega_id == transaccion_id)

    def filtrar(self, estado: EstadoCredito | None = None, socio_id: int | None = None) -> list[Credito]:
        consulta = select(Credito).order_by(Credito.id).options(
            joinedload(Credito.socio), selectinload(Credito.cuotas), joinedload(Credito.aprobacion)
        )
        if estado:
            consulta = consulta.where(Credito.estado == estado)
        if socio_id:
            consulta = consulta.where(Credito.socio_id == socio_id)
        return list(self.db.scalars(consulta))

    def entregados(self) -> list[Credito]:
        return list(self.db.scalars(
            select(Credito).where(Credito.estado.in_(ENTREGADOS)).options(selectinload(Credito.cuotas))
        ))

    def tiene_vigentes(self, socio_id: int) -> bool:
        return self.db.scalar(
            select(Credito.id).where(Credito.socio_id == socio_id, Credito.estado.in_(ENTREGADOS)).limit(1)
        ) is not None

    def tiene_mora(self, socio_id: int, hoy: date) -> bool:
        """Mira las fechas y no el estado, para no depender de la tarea diaria."""
        return self.db.scalar(
            select(Cuota.id).join(Cuota.credito).where(
                Credito.socio_id == socio_id, Credito.estado.in_(ENTREGADOS),
                Cuota.estado != EstadoCuota.PAGADA, Cuota.fecha_vencimiento < hoy,
            ).limit(1)
        ) is not None


class PagoCuotaRepository(Repositorio[PagoCuota]):
    modelo = PagoCuota

    def por_transaccion(self, transaccion_id: int) -> PagoCuota | None:
        return self._uno(PagoCuota.transaccion_id == transaccion_id)
