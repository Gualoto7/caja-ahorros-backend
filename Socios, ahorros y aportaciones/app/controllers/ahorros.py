from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.controllers.dependencias import (
    Ahorros, UsuarioActual, errores, requiere, responder, token_consulta,
)
from app.models.tipos import Modulo, Operacion
from app.schemas.comunes import Cedula, NumeroCuenta, ResponseRest
from app.schemas.socios import (
    ComprobanteOut, ConsultaOut, DepositoAportacionIn, OperacionAhorroIn, RetiroAportacionIn,
    TipoAportacionIn, TipoAportacionOut,
)

router = APIRouter(tags=["Ahorros y aportaciones"], responses=errores(400, 401, 403))
consulta = APIRouter(tags=["Servicio web de consulta"])

CONSULTAR = requiere(Modulo.APORTACIONES, Operacion.CONSULTAR)
CREAR = requiere(Modulo.APORTACIONES, Operacion.CREAR)
EDITAR = requiere(Modulo.APORTACIONES, Operacion.EDITAR)
CREADO = status.HTTP_201_CREATED


@router.post("/ahorros/depositos", response_model=ResponseRest[ComprobanteOut], status_code=CREADO,
             dependencies=[CREAR], summary="Depositar ahorros (RF-APO-02)", responses=errores(404, 409))
def depositar(datos: OperacionAhorroIn, servicio: Ahorros, usuario: UsuarioActual):
    return responder(ComprobanteOut, servicio.depositar(datos, usuario))


@router.post("/ahorros/retiros", response_model=ResponseRest[ComprobanteOut], status_code=CREADO,
             dependencies=[CREAR], summary="Retirar ahorros (RF-APO-03)", responses=errores(404, 409))
def retirar(datos: OperacionAhorroIn, servicio: Ahorros, usuario: UsuarioActual):
    return responder(ComprobanteOut, servicio.retirar(datos, usuario))


@router.post("/aportaciones/depositos", response_model=ResponseRest[ComprobanteOut], status_code=CREADO,
             dependencies=[CREAR], summary="Depositar aportación (RF-APO-04)", responses=errores(404, 409))
def depositar_aportacion(datos: DepositoAportacionIn, servicio: Ahorros, usuario: UsuarioActual):
    return responder(ComprobanteOut, servicio.depositar_aportacion(datos, usuario))


@router.post("/aportaciones/retiros", response_model=ResponseRest[ComprobanteOut], status_code=CREADO,
             dependencies=[CREAR], summary="Retirar aportaciones (RF-APO-05)", responses=errores(404, 409))
def retirar_aportacion(datos: RetiroAportacionIn, servicio: Ahorros, usuario: UsuarioActual):
    """Solo para socios inactivos y sin créditos vigentes."""
    return responder(ComprobanteOut, servicio.retirar_aportacion(datos, usuario))


@router.get("/tipos-aportacion", response_model=ResponseRest[TipoAportacionOut], dependencies=[CONSULTAR],
            summary="Listar tipos de aportación")
def listar_tipos(servicio: Ahorros):
    return responder(TipoAportacionOut, servicio.listar_tipos())


@router.post("/tipos-aportacion", response_model=ResponseRest[TipoAportacionOut], status_code=CREADO,
             dependencies=[EDITAR], summary="Crear tipo de aportación (RF-APO-01)", responses=errores(409))
def crear_tipo(datos: TipoAportacionIn, servicio: Ahorros):
    return responder(TipoAportacionOut, servicio.crear_tipo(datos))


@router.put("/tipos-aportacion/{id_tipo}", response_model=ResponseRest[TipoAportacionOut], dependencies=[EDITAR],
            summary="Editar tipo de aportación (RF-APO-01)", responses=errores(404, 409))
def editar_tipo(id_tipo: int, datos: TipoAportacionIn, servicio: Ahorros):
    return responder(TipoAportacionOut, servicio.editar_tipo(id_tipo, datos))


@router.delete("/tipos-aportacion/{id_tipo}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[EDITAR],
               summary="Eliminar un tipo sin depósitos (RF-APO-01)", responses=errores(404, 409))
def eliminar_tipo(id_tipo: int, servicio: Ahorros):
    servicio.eliminar_tipo(id_tipo)


@consulta.get("/consulta", response_model=ConsultaOut, dependencies=[Depends(token_consulta)],
              summary="Saldo y últimos 3 movimientos (RF-APO-06)", responses=errores(400, 401, 404))
def consultar(
    cedula: Annotated[Cedula, Query()], cuenta: Annotated[NumeroCuenta, Query()], servicio: Ahorros,
):
    """Servicio de solo lectura para aplicaciones externas. Usa su propio token."""
    return servicio.consultar_resumen(cedula, cuenta)
