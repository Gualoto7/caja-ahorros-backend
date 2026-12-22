"""Diario, asientos y plan de cuentas (SDD, figuras 6, 8 y 12)."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.seguridad import Usuario
from app.models.tipos import EstadoTransaccion, TipoCuentaContable, TipoTransaccion, dinero, texto_enum


class CuentaContable(Base):
    __tablename__ = "cuenta_contable"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[TipoCuentaContable] = mapped_column(texto_enum(TipoCuentaContable))
    acepta_movimientos: Mapped[bool]
    activa: Mapped[bool] = mapped_column(default=True)
    padre_id: Mapped[int | None] = mapped_column(ForeignKey("cuenta_contable.id"))


class Transaccion(Base):
    """Registro del diario de la caja (RF-ING-01). Nunca se elimina (AD-06)."""
    __tablename__ = "transaccion"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha_hora: Mapped[datetime] = mapped_column(index=True)
    tipo: Mapped[TipoTransaccion] = mapped_column(texto_enum(TipoTransaccion))
    monto: Mapped[Decimal] = mapped_column(dinero())
    referencia: Mapped[str] = mapped_column(String(120))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    estado: Mapped[EstadoTransaccion] = mapped_column(
        texto_enum(EstadoTransaccion), default=EstadoTransaccion.EN_PROCESO
    )
    usuario: Mapped[Usuario] = relationship()
    asiento: Mapped["AsientoContable"] = relationship(back_populates="transaccion")

    @property
    def comprobante(self) -> str:
        """Número secuencial de comprobante (RF-APO-02)."""
        return f"{self.id:08d}"


class AsientoContable(Base):
    __tablename__ = "asiento"

    id: Mapped[int] = mapped_column(primary_key=True)
    transaccion_id: Mapped[int] = mapped_column(ForeignKey("transaccion.id"), unique=True)
    fecha: Mapped[date] = mapped_column(index=True)
    descripcion: Mapped[str] = mapped_column(String(250))
    transaccion: Mapped[Transaccion] = relationship(back_populates="asiento")
    detalles: Mapped[list["DetalleAsiento"]] = relationship(back_populates="asiento", order_by="DetalleAsiento.id")

    def esta_cuadrado(self) -> bool:
        debe = sum(d.debe for d in self.detalles)
        haber = sum(d.haber for d in self.detalles)
        return len(self.detalles) >= 2 and debe == haber and debe > 0


class DetalleAsiento(Base):
    __tablename__ = "detalle_asiento"

    id: Mapped[int] = mapped_column(primary_key=True)
    asiento_id: Mapped[int] = mapped_column(ForeignKey("asiento.id"), index=True)
    cuenta_contable_id: Mapped[int] = mapped_column(ForeignKey("cuenta_contable.id"), index=True)
    debe: Mapped[Decimal] = mapped_column(dinero(), default=Decimal("0.00"))
    haber: Mapped[Decimal] = mapped_column(dinero(), default=Decimal("0.00"))
    asiento: Mapped[AsientoContable] = relationship(back_populates="detalles")
    cuenta_contable: Mapped[CuentaContable] = relationship()
