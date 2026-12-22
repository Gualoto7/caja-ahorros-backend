"""Repositorio genérico, equivalente al CrudRepository de la figura 1 de la tarea."""
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import Base

T = TypeVar("T", bound=Base)


class Repositorio(Generic[T]):
    """Accede a los datos. No confirma transacciones: eso lo decide el servicio."""

    modelo: type[T]

    def __init__(self, db: Session):
        self.db = db

    def obtener(self, id_) -> T | None:
        return self.db.get(self.modelo, id_)

    def listar(self) -> list[T]:
        return list(self.db.scalars(select(self.modelo).order_by(*self.modelo.__mapper__.primary_key)))

    def guardar(self, entidad: T) -> T:
        self.db.add(entidad)
        self.db.flush()
        return entidad

    def eliminar(self, entidad: T) -> None:
        self.db.delete(entidad)
        self.db.flush()

    def _uno(self, *condiciones) -> T | None:
        return self.db.scalar(select(self.modelo).where(*condiciones))
