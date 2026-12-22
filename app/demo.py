"""Carga usuarios y datos de demostración:  python -m app.demo

Solo para probar. Las contraseñas son públicas: no usar en un sistema real.
"""
from decimal import Decimal

from app.catalogos import preparar_base
from app.core.database import SesionEscritura
from app.models.tipos import Periodicidad
from app.repositories.seguridad import PerfilRepository, UsuarioRepository
from app.schemas.seguridad import UsuarioIn
from app.schemas.socios import CuentaAhorroIn, DepositoAportacionIn, SocioIn, TipoAportacionIn
from app.services.ahorros import AhorroService
from app.services.seguridad import SeguridadService
from app.services.socios import SocioService

CLAVE = "Caja2026*"
USUARIOS = [
    ("1700000001", "Administrador"),
    ("1700000019", "Cajero"),
    ("1700000027", "Analista de crédito"),
    ("1700000035", "Contador"),
    ("1700000043", "Gerente"),
]
CEDULA_SOCIO = "1710034065"


def cargar_demo() -> None:
    preparar_base()
    with SesionEscritura() as db:
        usuarios, seguridad = UsuarioRepository(db), SeguridadService(db)
        for cedula, perfil in USUARIOS:
            if usuarios.por_cedula(cedula) is None:
                seguridad.crear_usuario(UsuarioIn(
                    cedula=cedula, nombres=f"{perfil} Demo", correo=f"usuario{cedula[-2:]}@demo.com",
                    perfil_id=PerfilRepository(db).por_nombre(perfil).id, clave=CLAVE,
                ))
        socios, ahorros = SocioService(db), AhorroService(db)
        if not socios.buscar(CEDULA_SOCIO, None, 1, 0):
            cajero = usuarios.por_cedula(USUARIOS[1][0])
            socio = socios.registrar(SocioIn(
                cedula=CEDULA_SOCIO, nombres="Socio", apellidos="De Prueba", telefono="0990000000",
            ))
            socios.abrir_cuenta_ahorro(socio.id, CuentaAhorroIn(deposito_inicial=Decimal("500.00")), cajero)
            tipo = ahorros.crear_tipo(TipoAportacionIn(
                nombre="Aportación mensual", monto=Decimal("20.00"),
                periodicidad=Periodicidad.MENSUAL, obligatoria=True,
            ))
            ahorros.depositar_aportacion(
                DepositoAportacionIn(cedula=CEDULA_SOCIO, tipo_aportacion_id=tipo.id), cajero
            )
        cuenta = next(c for c in socios.buscar(CEDULA_SOCIO, None, 1, 0)[0].cuentas if c.numero.startswith("1"))
        print(f"Datos listos. Contraseña de todos los usuarios: {CLAVE}")
        for cedula, perfil in USUARIOS:
            print(f"  {perfil:<20} {cedula}")
        print(f"  Socio de prueba: cédula {CEDULA_SOCIO}, cuenta de ahorros {cuenta.numero}")


if __name__ == "__main__":
    cargar_demo()
