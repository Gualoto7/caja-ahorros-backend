from fastapi import APIRouter, status

from app.controllers.dependencias import Creditos, UsuarioActual, errores, requiere, responder
from app.models.tipos import EstadoCredito, Modulo, Operacion
from app.schemas.comunes import Cedula, ResponseRest
from app.schemas.creditos import (
    ActualizacionOut, CreditoDetalleOut, CreditoOut, EntregaIn, PagoIn, ProximoPagoOut, ReciboOut,
    ResolucionIn, SolicitudIn,
)

router = APIRouter(prefix="/creditos", tags=["Créditos"], responses=errores(400, 401, 403))

CONSULTAR = requiere(Modulo.CREDITOS, Operacion.CONSULTAR)
CREAR = requiere(Modulo.CREDITOS, Operacion.CREAR)
EDITAR = requiere(Modulo.CREDITOS, Operacion.EDITAR)


@router.get("", response_model=ResponseRest[CreditoOut], dependencies=[CONSULTAR], summary="Listar créditos",
            responses=errores(404))
def listar_creditos(servicio: Creditos, estado: EstadoCredito | None = None, cedula: Cedula | None = None):
    return responder(CreditoOut, servicio.listar(estado, cedula))


@router.post("", response_model=ResponseRest[CreditoOut], status_code=status.HTTP_201_CREATED,
             dependencies=[CREAR], summary="Solicitar crédito (RF-CRE-01 y 02)", responses=errores(404, 409))
def solicitar(datos: SolicitudIn, servicio: Creditos, usuario: UsuarioActual):
    """Queda «Solicitado», o «Rechazado» con el motivo si incumple una regla."""
    return responder(CreditoOut, servicio.solicitar(datos, usuario))


@router.post("/actualizar-estados", response_model=ResponseRest[ActualizacionOut], dependencies=[EDITAR],
             summary="Actualizar estados ahora (RF-CRE-07)")
def actualizar_estados(servicio: Creditos):
    """También se ejecuta solo, una vez al día."""
    return responder(ActualizacionOut, servicio.actualizar_estados())


@router.get("/{id_credito}", response_model=ResponseRest[CreditoDetalleOut], dependencies=[CONSULTAR],
            summary="Ver crédito y tabla de amortización (RF-CRE-04)", responses=errores(404))
def ver_credito(id_credito: int, servicio: Creditos):
    return responder(CreditoDetalleOut, servicio.obtener(id_credito))


@router.post("/{id_credito}/resolucion", response_model=ResponseRest[CreditoDetalleOut], dependencies=[CREAR],
             summary="Aprobar o rechazar (RF-CRE-03 y 04)", responses=errores(404, 409))
def resolver(id_credito: int, datos: ResolucionIn, servicio: Creditos, usuario: UsuarioActual):
    """Solo para el perfil Analista de crédito. Al aprobar genera la amortización."""
    return responder(CreditoDetalleOut, servicio.resolver(id_credito, datos, usuario))


@router.post("/{id_credito}/entrega", response_model=ResponseRest[CreditoDetalleOut], dependencies=[EDITAR],
             summary="Entregar crédito (RF-CRE-05)", responses=errores(404, 409))
def entregar(id_credito: int, datos: EntregaIn, servicio: Creditos, usuario: UsuarioActual):
    return responder(CreditoDetalleOut, servicio.entregar(id_credito, datos, usuario))


@router.get("/{id_credito}/proximo-pago", response_model=ResponseRest[ProximoPagoOut], dependencies=[CONSULTAR],
            summary="Ver el valor a pagar hoy, con mora", responses=errores(404, 409))
def proximo_pago(id_credito: int, servicio: Creditos):
    return responder(ProximoPagoOut, servicio.proximo_pago(id_credito))


@router.post("/{id_credito}/pagos", response_model=ResponseRest[ReciboOut], status_code=status.HTTP_201_CREATED,
             dependencies=[EDITAR], summary="Pagar la cuota más antigua (RF-CRE-06)", responses=errores(404, 409))
def pagar(id_credito: int, datos: PagoIn, servicio: Creditos, usuario: UsuarioActual):
    return responder(ReciboOut, servicio.pagar(id_credito, datos, usuario))
