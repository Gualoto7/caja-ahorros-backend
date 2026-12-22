"""Configuración de la aplicación leída de variables de entorno."""
import os
import secrets

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./caja_ahorros.db")

# Sin SECRET_KEY se genera una clave aleatoria: es seguro, pero las sesiones
# se cierran cada vez que se reinicia el servidor.
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
MINUTOS_TOKEN = int(os.getenv("MINUTOS_TOKEN", "60"))
DIAS_TOKEN_CONSULTA = int(os.getenv("DIAS_TOKEN_CONSULTA", "30"))

MAX_INTENTOS_FALLIDOS = 5  # RF-CFG-03

TAREAS_DIARIAS = os.getenv("TAREAS_DIARIAS", "1") == "1"  # RF-CRE-07 y RNF-07
CARPETA_RESPALDOS = os.getenv("CARPETA_RESPALDOS", "respaldos")
DIAS_RESPALDO = 30  # RNF-07
