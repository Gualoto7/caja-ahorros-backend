"""Punto de entrada de la API de la caja de ahorros."""
import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.catalogos import preparar_base
from app.controllers import ahorros, contabilidad, creditos, reportes, seguridad, socios
from app.core import config
from app.core.errors import ErrorNegocio
from app.schemas.comunes import ErrorRest
from app.services.tareas_diarias import ejecutar_cada_dia

DESCRIPCION = """
Backend del Sistema de Gestión de una Caja de Ahorros (Tarea 02.03).

**Para probar:** pulse *Authorize* e ingrese la cédula y la contraseña de un usuario
de demostración (están en el README). El servicio web de consulta usa un token aparte.
"""


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    preparar_base()
    tarea = asyncio.create_task(ejecutar_cada_dia()) if config.TAREAS_DIARIAS else None
    yield
    if tarea:
        tarea.cancel()
        with suppress(asyncio.CancelledError):
            await tarea


app = FastAPI(title="Caja de Ahorros API", version="1.0.0",
              description=DESCRIPCION, lifespan=ciclo_de_vida,
              swagger_ui_parameters={"defaultModelsExpandDepth": -1})

app.include_router(seguridad.auth, prefix="/api/v1")
for controlador in (ahorros.consulta, seguridad.router, socios.router, ahorros.router,
                    creditos.router, contabilidad.router, reportes.router):
    app.include_router(controlador, prefix="/api/v1")


@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse("/docs")


# --- Errores: todos salen con la misma estructura ---
MENSAJES = {
    "missing": "Campo obligatorio",
    "extra_forbidden": "Campo no permitido",
    "greater_than": "Debe ser mayor que {gt}",
    "greater_than_equal": "Debe ser mayor o igual que {ge}",
    "less_than_equal": "Debe ser menor o igual que {le}",
    "string_too_short": "Debe tener al menos {min_length} caracteres",
    "string_too_long": "Debe tener máximo {max_length} caracteres",
    "string_pattern_mismatch": "El formato no es válido",
    "decimal_max_places": "Debe tener máximo {decimal_places} decimales",
}


def _responder_errores(codigo: int, lista: list[ErrorRest]) -> JSONResponse:
    cabeceras = {"WWW-Authenticate": "Bearer"} if codigo == 401 else None
    cuerpo = {"data": [], "errors": [e.model_dump() for e in lista]}
    return JSONResponse(cuerpo, status_code=codigo, headers=cabeceras)


@app.exception_handler(ErrorNegocio)
def error_negocio(_peticion: Request, error: ErrorNegocio):
    return _responder_errores(error.codigo, [ErrorRest(codigo=error.codigo, mensaje=error.mensaje, campo=error.campo)])


@app.exception_handler(RequestValidationError)
def error_validacion(_peticion: Request, error: RequestValidationError):
    """La SRS pide 400 cuando el formato es inválido (FastAPI usa 422 por defecto)."""
    lista = []
    for detalle in error.errors():
        if detalle["type"] == "value_error":
            mensaje = str(detalle["ctx"]["error"])
        else:
            plantilla = MENSAJES.get(detalle["type"], "El valor no es válido")
            mensaje = plantilla.format(**detalle.get("ctx", {}))
        campo = ".".join(str(p) for p in detalle["loc"][1:]) or None
        lista.append(ErrorRest(codigo=400, mensaje=mensaje, campo=campo))
    return _responder_errores(400, lista)


@app.exception_handler(IntegrityError)
def error_integridad(_peticion: Request, _error: IntegrityError):
    return _responder_errores(409, [ErrorRest(codigo=409, mensaje="El registro entra en conflicto con datos existentes")])


@app.exception_handler(HTTPException)
def error_http(_peticion: Request, error: HTTPException):
    textos = {404: "La ruta no existe", 405: "Método no permitido"}
    mensaje = textos.get(error.status_code, str(error.detail))
    return _responder_errores(error.status_code, [ErrorRest(codigo=error.status_code, mensaje=mensaje)])


@app.exception_handler(Exception)
def error_inesperado(_peticion: Request, _error: Exception):
    return _responder_errores(500, [ErrorRest(codigo=500, mensaje="Error interno del servidor")])


def documentacion():
    """Quita de Swagger el error 422, porque esta API responde 400."""
    if not app.openapi_schema:
        esquema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
        for ruta in esquema["paths"].values():
            for operacion in ruta.values():
                operacion["responses"].pop("422", None)
        for nombre in ("HTTPValidationError", "ValidationError"):
            esquema["components"]["schemas"].pop(nombre, None)
        app.openapi_schema = esquema
    return app.openapi_schema


app.openapi = documentacion
