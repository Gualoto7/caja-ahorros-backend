"""Socios, cuentas y movimientos (SDD, figuras 3, 4 y 7)."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.errors import ReglaIncumplida
from app.models.contabilidad import Transaccion
from app.models.tipos import Estado, Periodicidad, TipoCuenta, TipoMovimiento, dinero, texto_enum


class Socio(Base):
    __tablename__ = "socio"

    id: Mapped[int] = mapped_column(primary_key=True)
    cedula: Mapped[str] = mapped_column(String(10), unique=True)
    nombres: Mapped[str] = mapped_column(String(80))
    apellidos: Mapped[str] = mapped_column(String(80), index=True)
    fecha_nacimiento: Mapped[date | None]
    direccion: Mapped[str | None] = mapped_column(String(200))
    telefono: Mapped[str] = mapped_column(String(15))
    correo: Mapped[str | None] = mapped_column(String(120))
    ocupacion: Mapped[str | None] = mapped_column(String(80))
    fecha_ingreso: Mapped[date]
    estado: Mapped[Estado] = mapped_column(texto_enum(Estado), default=Estado.ACTIVO)
    cuentas: Mapped[list["Cuenta"]] = relationship(back_populates="socio", order_by="Cuenta.id")

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO

    def activar(self) -> None:
        self.estado = Estado.ACTIVO

    def inactivar(self) -> None:
        self.estado = Estado.INACTIVO


class Cuenta(Base):
    """Clase abstracta: ahorro y aportaciones comparten la tabla CUENTA."""
    __tablename__ = "cuenta"
    __table_args__ = (CheckConstraint("saldo >= 0", name="saldo_no_negativo"),)
    __mapper_args__ = {"polymorphic_on": "tipo", "polymorphic_abstract": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(10), unique=True)
    socio_id: Mapped[int] = mapped_column(ForeignKey("socio.id"), index=True)
    tipo: Mapped[TipoCuenta] = mapped_column(texto_enum(TipoCuenta))
    saldo: Mapped[Decimal] = mapped_column(dinero(), default=Decimal("0.00"))
    fecha_apertura: Mapped[date]
    estado: Mapped[Estado] = mapped_column(texto_enum(Estado), default=Estado.ACTIVO)
    socio: Mapped[Socio] = relationship(back_populates="cuentas")

    def depositar(self, monto: Decimal) -> None:
        self.saldo += monto

    def retirar(self, monto: Decimal) -> None:
        if monto > self.saldo:
            raise ReglaIncumplida(f"Saldo insuficiente. Saldo disponible: {self.saldo:.2f}", "monto")
        self.saldo -= monto


class CuentaAhorro(Cuenta):
    __mapper_args__ = {"polymorphic_identity": TipoCuenta.AHORRO}

    tasa_interes: Mapped[Decimal | None] = mapped_column(dinero())


class CuentaAportaciones(Cuenta):
    __mapper_args__ = {"polymorphic_identity": TipoCuenta.APORTACIONES}


class TipoAportacion(Base):
    __tablename__ = "tipo_aportacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), unique=True)
    monto: Mapped[Decimal] = mapped_column(dinero())
    periodicidad: Mapped[Periodicidad] = mapped_column(texto_enum(Periodicidad))
    obligatoria: Mapped[bool] = mapped_column(default=False)


class Movimiento(Base):
    __tablename__ = "movimiento"

    id: Mapped[int] = mapped_column(primary_key=True)
    cuenta_id: Mapped[int] = mapped_column(ForeignKey("cuenta.id"), index=True)
    transaccion_id: Mapped[int] = mapped_column(ForeignKey("transaccion.id"), index=True)
    tipo_aportacion_id: Mapped[int | None] = mapped_column(ForeignKey("tipo_aportacion.id"))
    tipo: Mapped[TipoMovimiento] = mapped_column(texto_enum(TipoMovimiento))
    monto: Mapped[Decimal] = mapped_column(dinero())
    saldo_posterior: Mapped[Decimal] = mapped_column(dinero())
    cuenta: Mapped[Cuenta] = relationship()
    transaccion: Mapped[Transaccion] = relationship()
    tipo_aportacion: Mapped[TipoAportacion | None] = relationship()

    @property
    def fecha(self) -> datetime:
        return self.transaccion.fecha_hora
