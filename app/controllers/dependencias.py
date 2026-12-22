"""Dependencias que comparten los controladores: servicios, usuario y permisos."""
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AMBITO_CONSULTA, leer_token
from app.models import Usuario
from app.models.tipos import Modulo, Operacion
from app.schemas.comunes import RespuestaError, ResponseRest
from app.services.ahorros import AhorroService
from app.services.anulacion import AnulacionService
from app.services.contabilidad import ContabilidadService
from app.services.creditos import CreditoService
from app.services.reportes import ReporteService
from app.services.seguridad import ParametroService, SeguridadService
from app.services.socios import SocioService

BaseDatos = Annotated[Session, Depends(get_db)]


def _proveer(clase):
    def proveedor(db: BaseDatos):
        return clase(db)
    return Depends(proveedor)


Seguridad = Annotated[SeguridadService, _proveer(SeguridadService)]
Parametros = Annotated[ParametroService, _proveer(ParametroService)]
Socios = Annotated[SocioService, _proveer(SocioService)]
Ahorros = Annotated[AhorroService, _proveer(AhorroService)]
Creditos = Annotated[CreditoService, _proveer(CreditoService)]
Contabilidad = Annotated[ContabilidadService, _proveer(ContabilidadService)]
Anulaciones = Annotated[AnulacionService, _proveer(AnulacionService)]
Reportes = Annotated[ReporteService, _proveer(ReporteService)]

_token_sistema = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login", auto_error=False, scheme_name="Personal de la caja",
    description="Escriba la cédula en «username» y la contraseña en «password».",
)
_token_consulta = HTTPBearer(
    auto_error=False, scheme_name="Servicio web de consulta",
    description="Token generado en POST /api/v1/tokens-consulta.",
)


def usuario_actual(seguridad: Seguridad, token: Annotated[str | None, Depends(_token_sistema)]) -> Usuario:
    return seguridad.usuario_del_token(token)


UsuarioActual = Annotated[Usuario, Depends(usuario_actual)]


def requiere(modulo: Modulo, operacion: Operacion):
    """Exige un permiso por módulo y operación (RF-CFG-02)."""
    def verificar(usuario: UsuarioActual) -> None:
        SeguridadService.verificar_permiso(usuario, modulo, operacion)
    return Depends(verificar)


def token_consulta(
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(_token_consulta)],
) -> None:
    leer_token(credenciales.credentials if credenciales else None, AMBITO_CONSULTA)


def errores(*codigos: int) -> dict:
    """Documenta en Swagger los errores posibles de cada servicio."""
    textos = {
        400: "Datos con formato inválido", 401: "Falta el token o no es válido",
        403: "El perfil no tiene permiso", 404: "No existe", 409: "No cumple una regla de negocio",
    }
    return {
        c: {
            "model": RespuestaError, "description": textos[c],
            "content": {"application/json": {"example": {
                "data": [], "errors": [{"codigo": c, "mensaje": textos[c], "campo": None}],
            }}},
        }
        for c in codigos
    }


def responder(esquema, resultado) -> ResponseRest:
    """Convierte entidades o esquemas en la estructura común de respuesta."""
    elementos = resultado if isinstance(resultado, list) else [resultado]
    return ResponseRest[esquema](data=[esquema.model_validate(e) for e in elementos])
