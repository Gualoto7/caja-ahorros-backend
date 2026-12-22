from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.controllers.dependencias import (
    Parametros, Seguridad, UsuarioActual, errores, requiere, responder,
)
from app.models.tipos import Modulo, Operacion
from app.schemas.comunes import ResponseRest
from app.schemas.seguridad import (
    BitacoraOut, EstadoUsuarioIn, ParametroIn, ParametroOut, PerfilIn, PerfilOut, PermisosIn,
    TokenConsultaIn, TokenConsultaOut, TokenOut, UsuarioEditar, UsuarioIn, UsuarioOut,
)
from app.core.config import DIAS_TOKEN_CONSULTA

auth = APIRouter(prefix="/auth", tags=["Autenticación"])
router = APIRouter(tags=["Configuración"], responses=errores(400, 401, 403))

CONSULTAR = requiere(Modulo.CONFIGURACION, Operacion.CONSULTAR)
CREAR = requiere(Modulo.CONFIGURACION, Operacion.CREAR)
EDITAR = requiere(Modulo.CONFIGURACION, Operacion.EDITAR)


@auth.post("/login", response_model=TokenOut, summary="Iniciar sesión (RF-CFG-03)", responses=errores(400, 401, 403))
def iniciar_sesion(formulario: Annotated[OAuth2PasswordRequestForm, Depends()], servicio: Seguridad):
    """El usuario es la cédula. Tras 5 intentos fallidos seguidos se bloquea."""
    return TokenOut(access_token=servicio.iniciar_sesion(formulario.username, formulario.password))


@auth.get("/yo", response_model=ResponseRest[UsuarioOut], summary="Ver mi usuario y permisos", responses=errores(401))
def ver_mi_usuario(usuario: UsuarioActual):
    return responder(UsuarioOut, usuario)


@router.get("/usuarios", response_model=ResponseRest[UsuarioOut], dependencies=[CONSULTAR], summary="Listar usuarios")
def listar_usuarios(servicio: Seguridad):
    return responder(UsuarioOut, servicio.listar_usuarios())


@router.post("/usuarios", response_model=ResponseRest[UsuarioOut], status_code=status.HTTP_201_CREATED,
             dependencies=[CREAR], summary="Crear usuario (RF-CFG-01)", responses=errores(404, 409))
def crear_usuario(datos: UsuarioIn, servicio: Seguridad):
    return responder(UsuarioOut, servicio.crear_usuario(datos))


@router.put("/usuarios/{id_usuario}", response_model=ResponseRest[UsuarioOut], dependencies=[EDITAR],
            summary="Editar usuario (RF-CFG-01)", responses=errores(404))
def editar_usuario(id_usuario: int, datos: UsuarioEditar, servicio: Seguridad):
    return responder(UsuarioOut, servicio.editar_usuario(id_usuario, datos))


@router.patch("/usuarios/{id_usuario}/estado", response_model=ResponseRest[UsuarioOut], dependencies=[EDITAR],
              summary="Activar, desbloquear o inactivar usuario (RF-CFG-01)", responses=errores(404, 409))
def cambiar_estado(id_usuario: int, datos: EstadoUsuarioIn, servicio: Seguridad, usuario: UsuarioActual):
    return responder(UsuarioOut, servicio.cambiar_estado(id_usuario, datos.activo, usuario))


@router.get("/perfiles", response_model=ResponseRest[PerfilOut], dependencies=[CONSULTAR], summary="Listar perfiles")
def listar_perfiles(servicio: Seguridad):
    return responder(PerfilOut, servicio.listar_perfiles())


@router.post("/perfiles", response_model=ResponseRest[PerfilOut], status_code=status.HTTP_201_CREATED,
             dependencies=[CREAR], summary="Crear perfil (RF-CFG-02)", responses=errores(409))
def crear_perfil(datos: PerfilIn, servicio: Seguridad):
    return responder(PerfilOut, servicio.crear_perfil(datos))


@router.put("/perfiles/{id_perfil}/permisos", response_model=ResponseRest[PerfilOut], dependencies=[EDITAR],
            summary="Cambiar los permisos de un perfil (RF-CFG-02)", responses=errores(404, 409))
def cambiar_permisos(id_perfil: int, datos: PermisosIn, servicio: Seguridad, usuario: UsuarioActual):
    return responder(PerfilOut, servicio.cambiar_permisos(id_perfil, datos.permisos, usuario))


@router.get("/parametros", response_model=ResponseRest[ParametroOut], dependencies=[CONSULTAR],
            summary="Listar parámetros")
def listar_parametros(servicio: Parametros):
    return responder(ParametroOut, servicio.listar())


@router.get("/parametros/bitacora", response_model=ResponseRest[BitacoraOut], dependencies=[CONSULTAR],
            summary="Ver los cambios de parámetros (RF-CFG-07)")
def ver_bitacora(servicio: Parametros, clave: str | None = None):
    return responder(BitacoraOut, servicio.ver_bitacora(clave))


@router.put("/parametros/{clave}", response_model=ResponseRest[ParametroOut], dependencies=[EDITAR],
            summary="Cambiar un parámetro (RF-CFG-06)", responses=errores(404))
def cambiar_parametro(clave: str, datos: ParametroIn, servicio: Parametros, usuario: UsuarioActual):
    return responder(ParametroOut, servicio.cambiar(clave, datos.valor, usuario))


@router.post("/tokens-consulta", response_model=ResponseRest[TokenConsultaOut], status_code=status.HTTP_201_CREATED,
             dependencies=[CREAR], summary="Generar un token para el servicio web (RNF-04)")
def crear_token_consulta(datos: TokenConsultaIn, servicio: Seguridad):
    token = servicio.token_consulta(datos.aplicacion)
    return responder(TokenConsultaOut, TokenConsultaOut(token=token, vence_en_dias=DIAS_TOKEN_CONSULTA))
