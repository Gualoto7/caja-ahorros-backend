"""Conexión a la base de datos y sesión por petición (AD-02)."""
from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core import config


class Base(DeclarativeBase):
    pass


ES_SQLITE = config.DATABASE_URL.startswith("sqlite")

engine = create_engine(
    config.DATABASE_URL,
    connect_args={"timeout": 30, "check_same_thread": False} if ES_SQLITE else {},
)

if ES_SQLITE:

    @event.listens_for(engine, "connect")
    def _configurar_sqlite(conexion, _registro):
        conexion.isolation_level = None  # SQLAlchemy controla el BEGIN
        conexion.execute("PRAGMA foreign_keys=ON")
        conexion.execute("PRAGMA journal_mode=WAL")

    @event.listens_for(engine, "begin")
    def _iniciar_transaccion(conexion):
        # Una escritura toma el bloqueo ANTES de leer el saldo. Así dos retiros
        # simultáneos no pueden partir del mismo saldo.
        escritura = conexion.get_execution_options().get("escritura")
        conexion.exec_driver_sql("BEGIN IMMEDIATE" if escritura else "BEGIN")


SesionLectura = sessionmaker(engine, expire_on_commit=False)
SesionEscritura = sessionmaker(engine.execution_options(escritura=True), expire_on_commit=False)


def get_db(request: Request):
    """Entrega una sesión por petición.

    El servicio confirma con commit(); si ocurre un error antes, al cerrar la
    sesión se revierte todo (RNF-05).
    """
    fabrica = SesionLectura if request.method == "GET" else SesionEscritura
    db: Session = fabrica()
    try:
        yield db
    finally:
        db.close()
