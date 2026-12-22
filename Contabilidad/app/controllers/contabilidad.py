from typing import Annotated

from fastapi import APIRouter, Query, status

from app.controllers.dependencias import (
    Anulaciones, Contabilidad, UsuarioActual, errores, requiere, responder,
)
from app.models.tipos import Modulo, Operacion
from app.schemas.comunes import ResponseRest
from app.schemas.contabilidad import (
    AnulacionIn, CuentaContableEditar, CuentaContableIn, CuentaContableOut, TransaccionDetalleOut,
    TransaccionOut,
)
from app.services.reportes import detallar_asiento

router = APIRouter(tags=["Contabilidad"], responses=errores(400, 401, 403))

CONSULTAR = requiere(Modulo.CONTABILIDAD, Operacion.CONSULTAR)
CREAR = requiere(Modulo.CONTABILIDAD, Operacion.CREAR)
EDITAR = requiere(Modulo.CONTABILIDAD, Operacion.EDITAR)
ANULAR = requiere(Modulo.CONTABILIDAD, Operacion.ANULAR)


@router.get("/cuentas-contables", response_model=ResponseRest[CuentaContableOut], dependencies=[CONSULTAR],
            summary="Ver plan de cuentas")
def listar_cuentas(servicio: Contabilidad):
    return responder(CuentaContableOut, servicio.listar_cuentas())


@router.post("/cuentas-contables", response_model=ResponseRest[CuentaContableOut],
             status_code=status.HTTP_201_CREATED, dependencies=[CREAR],
             summary="Crear cuenta contable (RF-CFG-04)", responses=errores(404, 409))
def crear_cuenta(datos: CuentaContableIn, servicio: Contabilidad):
    return responder(CuentaContableOut, servicio.crear_cuenta(datos))


@router.put("/cuentas-contables/{id_cuenta}", response_model=ResponseRest[CuentaContableOut], dependencies=[EDITAR],
            summary="Editar o inactivar cuenta contable (RF-CFG-04)", responses=errores(404, 409))
def editar_cuenta(id_cuenta: int, datos: CuentaContableEditar, servicio: Contabilidad):
    return responder(CuentaContableOut, servicio.editar_cuenta(id_cuenta, datos))


@router.delete("/cuentas-contables/{id_cuenta}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[EDITAR],
               summary="Eliminar una cuenta sin movimientos (RF-CFG-05)", responses=errores(404, 409))
def eliminar_cuenta(id_cuenta: int, servicio: Contabilidad):
    servicio.eliminar_cuenta(id_cuenta)


@router.get("/transacciones", response_model=ResponseRest[TransaccionOut], dependencies=[CONSULTAR],
            summary="Ver diario de la caja (RF-ING-01)")
def listar_transacciones(
    servicio: Contabilidad, limite: Annotated[int, Query(ge=1, le=200)] = 50,
    desde: Annotated[int, Query(ge=0)] = 0,
):
    return responder(TransaccionOut, servicio.listar_transacciones(limite, desde))


@router.get("/transacciones/{id_transaccion}", response_model=ResponseRest[TransaccionDetalleOut],
            dependencies=[CONSULTAR], summary="Ver transacción y su asiento (RF-ING-02)", responses=errores(404))
def ver_transaccion(id_transaccion: int, servicio: Contabilidad):
    transaccion = servicio.obtener_transaccion(id_transaccion)
    datos = TransaccionOut.model_validate(transaccion).model_dump()
    return responder(TransaccionDetalleOut, datos | {"asiento": detallar_asiento(transaccion.asiento)})


@router.post("/transacciones/{id_transaccion}/anulacion", response_model=ResponseRest[TransaccionOut],
             status_code=status.HTTP_201_CREATED, dependencies=[ANULAR],
             summary="Anular con asiento de reverso (RF-ING-04)", responses=errores(404, 409))
def anular(id_transaccion: int, datos: AnulacionIn, servicio: Anulaciones, usuario: UsuarioActual):
    """Solo para el perfil Contador. Devuelve la transacción de reverso."""
    return responder(TransaccionOut, servicio.anular(id_transaccion, datos.motivo, usuario))
