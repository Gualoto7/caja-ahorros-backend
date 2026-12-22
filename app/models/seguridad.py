"""Usuarios, perfiles, permisos y parámetros (SDD, figuras 2 y 7)."""
from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import MAX_INTENTOS_FALLIDOS
from app.core.database import Base
from app.models.tipos import EstadoUsuario, Modulo, Operacion, texto_enum


class Perfil(Base):
    __tablename__ = "perfil"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), unique=True)
    permisos: Mapped[list["Permiso"]] = relationship(back_populates="perfil", cascade="all, delete-orphan")

    def permite(self, modulo: Modulo, operacion: Operacion) -> bool:
        return any(p.modulo == modulo and p.operacion == operacion for p in self.permisos)


class Permiso(Base):
    __tablename__ = "permiso"
    __table_args__ = (UniqueConstraint("perfil_id", "modulo", "operacion"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    perfil_id: Mapped[int] = mapped_column(ForeignKey("perfil.id"))
    modulo: Mapped[Modulo] = mapped_column(texto_enum(Modulo))
    operacion: Mapped[Operacion] = mapped_column(texto_enum(Operacion))
    perfil: Mapped[Perfil] = relationship(back_populates="permisos")


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    cedula: Mapped[str] = mapped_column(String(10), unique=True)
    nombres: Mapped[str] = mapped_column(String(120))
    correo: Mapped[str] = mapped_column(String(120))
    clave_hash: Mapped[str] = mapped_column(String(80))
    perfil_id: Mapped[int] = mapped_column(ForeignKey("perfil.id"))
    estado: Mapped[EstadoUsuario] = mapped_column(texto_enum(EstadoUsuario), default=EstadoUsuario.ACTIVO)
    intentos_fallidos: Mapped[int] = mapped_column(default=0)
    perfil: Mapped[Perfil] = relationship()

    def registrar_fallo(self) -> None:
        self.intentos_fallidos += 1
        if self.intentos_fallidos >= MAX_INTENTOS_FALLIDOS:
            self.bloquear()

    def bloquear(self) -> None:
        self.estado = EstadoUsuario.BLOQUEADO


class Parametro(Base):
    __tablename__ = "parametro"

    clave: Mapped[str] = mapped_column(String(50), primary_key=True)
    valor: Mapped[str] = mapped_column(String(50))


class BitacoraParametro(Base):
    __tablename__ = "bitacora_parametro"

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(ForeignKey("parametro.clave"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    valor_anterior: Mapped[str] = mapped_column(String(50))
    valor_nuevo: Mapped[str] = mapped_column(String(50))
    fecha_hora: Mapped[datetime]
    usuario: Mapped[Usuario] = relationship()
