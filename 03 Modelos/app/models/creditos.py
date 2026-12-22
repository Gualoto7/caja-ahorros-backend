"""Ciclo de vida del crédito (SDD, figuras 5, 8 y 11)."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.contabilidad import Transaccion
from app.models.seguridad import Usuario
from app.models.socios import Socio
from app.models.tipos import EstadoCredito, EstadoCuota, ResultadoAprobacion, dinero, texto_enum


class Credito(Base):
    __tablename__ = "credito"

    id: Mapped[int] = mapped_column(primary_key=True)
    socio_id: Mapped[int] = mapped_column(ForeignKey("socio.id"), index=True)
    monto: Mapped[Decimal] = mapped_column(dinero())
    plazo_meses: Mapped[int]
    destino: Mapped[str] = mapped_column(String(200))
    tasa_anual: Mapped[Decimal] = mapped_column(dinero())
    estado: Mapped[EstadoCredito] = mapped_column(texto_enum(EstadoCredito), index=True)
    fecha_solicitud: Mapped[date]
    # No está en la SDD: permite ubicar el crédito al anular su entrega.
    transaccion_entrega_id: Mapped[int | None] = mapped_column(ForeignKey("transaccion.id"))
    socio: Mapped[Socio] = relationship()
    cuotas: Mapped[list["Cuota"]] = relationship(
        back_populates="credito", order_by="Cuota.numero", cascade="all, delete-orphan"
    )
    aprobacion: Mapped["Aprobacion | None"] = relationship(back_populates="credito")

    @property
    def cuota_pendiente(self) -> "Cuota | None":
        """La cuota sin pagar más antigua (RF-CRE-06)."""
        return next((c for c in self.cuotas if c.estado != EstadoCuota.PAGADA), None)

    def actualizar_estado(self, hoy: date) -> None:
        """Vigente, EnMora o Cancelado según vencimientos y pagos (RF-CRE-07)."""
        if self.estado not in (EstadoCredito.VIGENTE, EstadoCredito.EN_MORA, EstadoCredito.CANCELADO):
            return
        for cuota in self.cuotas:
            if cuota.estado != EstadoCuota.PAGADA:
                vencida = cuota.fecha_vencimiento < hoy
                cuota.estado = EstadoCuota.VENCIDA if vencida else EstadoCuota.PENDIENTE
        estados = {c.estado for c in self.cuotas}
        if EstadoCuota.VENCIDA in estados:
            self.estado = EstadoCredito.EN_MORA
        elif EstadoCuota.PENDIENTE in estados:
            self.estado = EstadoCredito.VIGENTE
        else:
            self.estado = EstadoCredito.CANCELADO


class Cuota(Base):
    __tablename__ = "cuota"

    id: Mapped[int] = mapped_column(primary_key=True)
    credito_id: Mapped[int] = mapped_column(ForeignKey("credito.id"), index=True)
    numero: Mapped[int]
    fecha_vencimiento: Mapped[date]
    capital: Mapped[Decimal] = mapped_column(dinero())
    interes: Mapped[Decimal] = mapped_column(dinero())
    valor_cuota: Mapped[Decimal] = mapped_column(dinero())
    saldo: Mapped[Decimal] = mapped_column(dinero())
    estado: Mapped[EstadoCuota] = mapped_column(texto_enum(EstadoCuota), default=EstadoCuota.PENDIENTE)
    credito: Mapped[Credito] = relationship(back_populates="cuotas")


class PagoCuota(Base):
    __tablename__ = "pago_cuota"

    id: Mapped[int] = mapped_column(primary_key=True)
    cuota_id: Mapped[int] = mapped_column(ForeignKey("cuota.id"), index=True)
    transaccion_id: Mapped[int] = mapped_column(ForeignKey("transaccion.id"), index=True)
    fecha: Mapped[date]
    monto: Mapped[Decimal] = mapped_column(dinero())
    interes_mora: Mapped[Decimal] = mapped_column(dinero())
    cuota: Mapped[Cuota] = relationship()
    transaccion: Mapped[Transaccion] = relationship()


class Aprobacion(Base):
    __tablename__ = "aprobacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    credito_id: Mapped[int] = mapped_column(ForeignKey("credito.id"), unique=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    resultado: Mapped[ResultadoAprobacion] = mapped_column(texto_enum(ResultadoAprobacion))
    observacion: Mapped[str] = mapped_column(String(500))
    fecha_hora: Mapped[datetime]
    credito: Mapped[Credito] = relationship(back_populates="aprobacion")
    usuario: Mapped[Usuario] = relationship()
