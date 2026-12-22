"""Tareas automáticas: estado de créditos (RF-CRE-07) y respaldo (RNF-07)."""
import asyncio
import logging
import sqlite3
from contextlib import closing
from datetime import datetime, time, timedelta
from pathlib import Path

from app.core import config, reloj
from app.core.database import ES_SQLITE, SesionEscritura, engine
from app.services.creditos import CreditoService

registro = logging.getLogger("uvicorn.error")


def respaldar() -> Path | None:
    """Copia la base SQLite una vez al día y borra las copias de más de 30 días."""
    if not ES_SQLITE:
        registro.warning("Respaldo automático solo para SQLite: use la herramienta de su motor")
        return None
    carpeta = Path(config.CARPETA_RESPALDOS)
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"caja_{reloj.hoy():%Y%m%d}.db"
    if not destino.exists():
        temporal = destino.with_suffix(".tmp")
        with closing(sqlite3.connect(engine.url.database)) as origen, closing(sqlite3.connect(temporal)) as copia:
            origen.backup(copia)
        temporal.replace(destino)
    limite = reloj.hoy() - timedelta(days=config.DIAS_RESPALDO)
    for copia in carpeta.glob("caja_????????.db"):
        try:
            fecha = datetime.strptime(copia.stem, "caja_%Y%m%d").date()
        except ValueError:
            continue
        if fecha < limite:
            copia.unlink()
    return destino


def actualizar_creditos() -> None:
    with SesionEscritura() as db:
        CreditoService(db).actualizar_estados()


async def ejecutar_cada_dia() -> None:
    """Corre al iniciar el servidor y luego cada día a las 00:05."""
    while True:
        for tarea in (actualizar_creditos, respaldar):
            try:
                await asyncio.to_thread(tarea)
            except Exception:
                registro.exception("Falló la tarea diaria %s", tarea.__name__)
        manana = datetime.combine(reloj.hoy() + timedelta(days=1), time(0, 5))
        await asyncio.sleep((manana - reloj.ahora()).total_seconds())
