from sqlalchemy import select

from app.models import BitacoraParametro, Parametro, Perfil, Usuario
from app.repositories.base import Repositorio


class UsuarioRepository(Repositorio[Usuario]):
    modelo = Usuario

    def por_cedula(self, cedula: str) -> Usuario | None:
        return self._uno(Usuario.cedula == cedula)


class PerfilRepository(Repositorio[Perfil]):
    modelo = Perfil

    def por_nombre(self, nombre: str) -> Perfil | None:
        return self._uno(Perfil.nombre == nombre)


class ParametroRepository(Repositorio[Parametro]):
    modelo = Parametro


class BitacoraRepository(Repositorio[BitacoraParametro]):
    modelo = BitacoraParametro

    def recientes(self, clave: str | None) -> list[BitacoraParametro]:
        consulta = select(BitacoraParametro).order_by(BitacoraParametro.id.desc())
        if clave:
            consulta = consulta.where(BitacoraParametro.clave == clave)
        return list(self.db.scalars(consulta))
