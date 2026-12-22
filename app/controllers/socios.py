from typing import Annotated

from fastapi import APIRouter, Query, status

from app.controllers.dependencias import Socios, UsuarioActual, errores, requiere, responder
from app.models.tipos import Modulo, Operacion
from app.schemas.comunes import Cedula, ResponseRest
from app.schemas.socios import (
    ComprobanteOut, CuentaAhorroIn, EstadoSocioIn, SocioEditar, SocioIn, SocioOut,
)

router = APIRouter(prefix="/socios", tags=["Socios"], responses=errores(400, 401, 403))

CONSULTAR = requiere(Modulo.SOCIOS, Operacion.CONSULTAR)
CREAR = requiere(Modulo.SOCIOS, Operacion.CREAR)
EDITAR = requiere(Modulo.SOCIOS, Operacion.EDITAR)


@router.get("", response_model=ResponseRest[SocioOut], dependencies=[CONSULTAR],
            summary="Buscar socios por cédula o apellidos (RF-SOC-03)")
def buscar_socios(
    servicio: Socios, cedula: Cedula | None = None, apellidos: str | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 50, desde: Annotated[int, Query(ge=0)] = 0,
):
    return responder(SocioOut, servicio.buscar(cedula, apellidos, limite, desde))


@router.post("", response_model=ResponseRest[SocioOut], status_code=status.HTTP_201_CREATED, dependencies=[CREAR],
             summary="Registrar socio (RF-SOC-01, 02 y 06)", responses=errores(409))
def registrar_socio(datos: SocioIn, servicio: Socios):
    """Valida la cédula y crea automáticamente la cuenta de aportaciones."""
    return responder(SocioOut, servicio.registrar(datos))


@router.get("/{id_socio}", response_model=ResponseRest[SocioOut], dependencies=[CONSULTAR],
            summary="Ver un socio y sus cuentas", responses=errores(404))
def ver_socio(id_socio: int, servicio: Socios):
    return responder(SocioOut, servicio.obtener(id_socio))


@router.put("/{id_socio}", response_model=ResponseRest[SocioOut], dependencies=[EDITAR],
            summary="Editar socio (RF-SOC-03)", responses=errores(404))
def editar_socio(id_socio: int, datos: SocioEditar, servicio: Socios):
    return responder(SocioOut, servicio.editar(id_socio, datos))


@router.patch("/{id_socio}/estado", response_model=ResponseRest[SocioOut], dependencies=[EDITAR],
              summary="Activar o inactivar socio (RF-SOC-04)", responses=errores(404))
def cambiar_estado(id_socio: int, datos: EstadoSocioIn, servicio: Socios):
    return responder(SocioOut, servicio.cambiar_estado(id_socio, datos.activo))


@router.post("/{id_socio}/cuentas-ahorro", response_model=ResponseRest[ComprobanteOut],
             status_code=status.HTTP_201_CREATED, dependencies=[CREAR],
             summary="Abrir cuenta de ahorros (RF-SOC-05)", responses=errores(404, 409))
def abrir_cuenta(id_socio: int, datos: CuentaAhorroIn, servicio: Socios, usuario: UsuarioActual):
    return responder(ComprobanteOut, servicio.abrir_cuenta_ahorro(id_socio, datos, usuario))
