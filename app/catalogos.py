"""Datos que el sistema necesita para funcionar: perfiles, parámetros y plan de cuentas."""
from sqlalchemy.orm import Session

import app.models  # noqa: F401  registra las tablas
from app.core.database import Base, SesionEscritura, engine
from app.models import CuentaContable, Parametro, Perfil, Permiso
from app.models.tipos import Modulo, Operacion, TipoCuentaContable
from app.repositories.contabilidad import CuentaContableRepository
from app.repositories.seguridad import ParametroRepository, PerfilRepository
from app.services.seguridad import ParametroService

C, N, E, A = Operacion.CONSULTAR, Operacion.CREAR, Operacion.EDITAR, Operacion.ANULAR

PERFILES = {
    "Administrador": {
        Modulo.CONFIGURACION: (C, N, E, A), Modulo.SOCIOS: (C, N, E), Modulo.APORTACIONES: (C, E),
        Modulo.CREDITOS: (C, E), Modulo.CONTABILIDAD: (C, N, E), Modulo.REPORTES: (C,),
    },
    "Cajero": {Modulo.SOCIOS: (C, N, E), Modulo.APORTACIONES: (C, N), Modulo.CREDITOS: (C, N, E)},
    "Analista de crédito": {Modulo.SOCIOS: (C,), Modulo.CREDITOS: (C, N), Modulo.REPORTES: (C,)},
    "Contador": {
        Modulo.CONFIGURACION: (C,), Modulo.SOCIOS: (C,), Modulo.APORTACIONES: (C,), Modulo.CREDITOS: (C,),
        Modulo.CONTABILIDAD: (C, N, E, A), Modulo.REPORTES: (C,),
    },
    "Gerente": {modulo: (C,) for modulo in Modulo},
}

T = TipoCuentaContable
# Plan simplificado de ejemplo: (código, nombre, tipo, acepta movimientos).
PLAN = [
    ("1", "Activo", T.ACTIVO, False),
    ("1.1", "Fondos disponibles", T.ACTIVO, False),
    ("1.1.01", "Caja", T.ACTIVO, True),
    ("1.2", "Cartera", T.ACTIVO, False),
    ("1.2.01", "Cartera de créditos", T.ACTIVO, True),
    ("2", "Pasivo", T.PASIVO, False),
    ("2.1", "Obligaciones con socios", T.PASIVO, False),
    ("2.1.01", "Depósitos de ahorro", T.PASIVO, True),
    ("3", "Patrimonio", T.PATRIMONIO, False),
    ("3.1", "Capital social", T.PATRIMONIO, False),
    ("3.1.01", "Aportes de socios", T.PATRIMONIO, True),
    ("4", "Ingresos", T.INGRESO, False),
    ("4.1", "Ingresos financieros", T.INGRESO, False),
    ("4.1.01", "Intereses de créditos", T.INGRESO, True),
    ("4.1.02", "Intereses de mora", T.INGRESO, True),
    ("5", "Gastos", T.GASTO, False),
]


def cargar_catalogos(db: Session) -> None:
    """Crea solo lo que falta. Se puede ejecutar muchas veces."""
    perfiles, parametros, cuentas = PerfilRepository(db), ParametroRepository(db), CuentaContableRepository(db)
    for nombre, modulos in PERFILES.items():
        if perfiles.por_nombre(nombre) is None:
            permisos = [Permiso(modulo=m, operacion=o) for m, operaciones in modulos.items() for o in operaciones]
            perfiles.guardar(Perfil(nombre=nombre, permisos=permisos))
    for clave, valor in ParametroService.INICIALES.items():
        if parametros.obtener(clave) is None:
            parametros.guardar(Parametro(clave=clave, valor=valor))
    if not cuentas.listar():
        for codigo, nombre, tipo, acepta in PLAN:
            padre = cuentas.por_codigo(codigo.rpartition(".")[0])
            cuentas.guardar(CuentaContable(
                codigo=codigo, nombre=nombre, tipo=tipo, acepta_movimientos=acepta,
                padre_id=padre.id if padre else None,
            ))
    db.commit()


def preparar_base() -> None:
    Base.metadata.create_all(engine)
    with SesionEscritura() as db:
        cargar_catalogos(db)
