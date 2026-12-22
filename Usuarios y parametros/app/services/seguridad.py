"""Usuarios, perfiles, autenticación y parámetros (RF-CFG-01, 02, 03, 06 y 07)."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.core import config, reloj
from app.core.errors import DatosInvalidos, NoAutenticado, NoEncontrado, ReglaIncumplida, SinPermiso
from app.core.security import (
    AMBITO_CONSULTA, AMBITO_SISTEMA, cifrar_clave, crear_token, leer_token, verificar_clave,
)
from app.models import BitacoraParametro, Parametro, Perfil, Permiso, Usuario
from app.models.tipos import EstadoUsuario, Modulo, Operacion
from app.repositories.seguridad import (
    BitacoraRepository, ParametroRepository, PerfilRepository, UsuarioRepository,
)
from app.schemas.seguridad import PerfilIn, PermisoIO, UsuarioEditar, UsuarioIn

CREDENCIALES_INCORRECTAS = "Usuario o contraseña incorrectos"


class SeguridadService:
    def __init__(self, db: Session):
        self.db = db
        self.usuarios = UsuarioRepository(db)
        self.perfiles = PerfilRepository(db)

    # --- Autenticación ---
    def iniciar_sesion(self, cedula: str, clave: str) -> str:
        usuario = self.usuarios.por_cedula(cedula)
        if usuario is None:
            raise NoAutenticado(CREDENCIALES_INCORRECTAS)
        if usuario.estado == EstadoUsuario.BLOQUEADO:
            raise SinPermiso("Usuario bloqueado por intentos fallidos. Contacte al administrador")
        if not verificar_clave(clave, usuario.clave_hash):
            usuario.registrar_fallo()
            self.db.commit()  # el intento fallido debe quedar guardado
            raise NoAutenticado(CREDENCIALES_INCORRECTAS)
        if usuario.estado != EstadoUsuario.ACTIVO:
            raise SinPermiso("El usuario está inactivo")
        usuario.intentos_fallidos = 0
        self.db.commit()
        return crear_token(usuario.cedula, AMBITO_SISTEMA, timedelta(minutes=config.MINUTOS_TOKEN))

    def usuario_del_token(self, token: str | None) -> Usuario:
        usuario = self.usuarios.por_cedula(leer_token(token, AMBITO_SISTEMA))
        if usuario is None or usuario.estado != EstadoUsuario.ACTIVO:
            raise NoAutenticado("El usuario ya no está activo")
        return usuario

    @staticmethod
    def verificar_permiso(usuario: Usuario, modulo: Modulo, operacion: Operacion) -> None:
        if not usuario.perfil.permite(modulo, operacion):
            raise SinPermiso(f"Su perfil no permite {operacion} en el módulo {modulo}")

    @staticmethod
    def token_consulta(aplicacion: str) -> str:
        return crear_token(aplicacion, AMBITO_CONSULTA, timedelta(days=config.DIAS_TOKEN_CONSULTA))

    # --- Usuarios ---
    def listar_usuarios(self) -> list[Usuario]:
        return self.usuarios.listar()

    def crear_usuario(self, datos: UsuarioIn) -> Usuario:
        if self.usuarios.por_cedula(datos.cedula):
            raise ReglaIncumplida("Ya existe un usuario con esa cédula", "cedula")
        usuario = Usuario(
            cedula=datos.cedula, nombres=datos.nombres, correo=datos.correo,
            clave_hash=cifrar_clave(datos.clave), perfil=self._perfil(datos.perfil_id),
        )
        self.usuarios.guardar(usuario)
        self.db.commit()
        return usuario

    def editar_usuario(self, id_: int, datos: UsuarioEditar) -> Usuario:
        usuario = self._usuario(id_)
        usuario.nombres = datos.nombres
        usuario.correo = datos.correo
        usuario.perfil = self._perfil(datos.perfil_id)
        if datos.clave:
            usuario.clave_hash = cifrar_clave(datos.clave)
        self.db.commit()
        return usuario

    def cambiar_estado(self, id_: int, activo: bool, responsable: Usuario) -> Usuario:
        usuario = self._usuario(id_)
        if usuario.id == responsable.id and not activo:
            raise ReglaIncumplida("No puede inactivar su propio usuario")
        usuario.estado = EstadoUsuario.ACTIVO if activo else EstadoUsuario.INACTIVO
        usuario.intentos_fallidos = 0
        self.db.commit()
        return usuario

    # --- Perfiles ---
    def listar_perfiles(self) -> list[Perfil]:
        return self.perfiles.listar()

    def crear_perfil(self, datos: PerfilIn) -> Perfil:
        if self.perfiles.por_nombre(datos.nombre):
            raise ReglaIncumplida("Ya existe un perfil con ese nombre", "nombre")
        perfil = self.perfiles.guardar(Perfil(nombre=datos.nombre))
        self._asignar(perfil, datos.permisos)
        self.db.commit()
        return perfil

    def cambiar_permisos(self, id_: int, permisos: list[PermisoIO], responsable: Usuario) -> Perfil:
        perfil = self._perfil(id_)
        if perfil.id == responsable.perfil_id:
            raise ReglaIncumplida("No puede cambiar los permisos de su propio perfil")
        perfil.permisos.clear()
        self.db.flush()  # borra los permisos anteriores antes de insertar los nuevos
        self._asignar(perfil, permisos)
        self.db.commit()
        return perfil

    @staticmethod
    def _asignar(perfil: Perfil, permisos: list[PermisoIO]) -> None:
        for modulo, operacion in sorted({(p.modulo, p.operacion) for p in permisos}):
            perfil.permisos.append(Permiso(modulo=modulo, operacion=operacion))

    def _usuario(self, id_: int) -> Usuario:
        usuario = self.usuarios.obtener(id_)
        if usuario is None:
            raise NoEncontrado("El usuario no existe")
        return usuario

    def _perfil(self, id_: int) -> Perfil:
        perfil = self.perfiles.obtener(id_)
        if perfil is None:
            raise NoEncontrado("El perfil no existe", "perfil_id")
        return perfil


class ParametroService:
    # Valores de ejemplo: la SRS indica que la gerencia debe confirmarlos.
    INICIALES = {
        "tasa_interes_ahorros": "3.00",
        "tasa_interes_creditos": "15.00",
        "tasa_mora": "18.00",
        "monto_minimo_apertura": "10.00",
        "plazo_maximo_meses": "48",
        "factor_maximo_credito": "3.00",
    }

    def __init__(self, db: Session):
        self.db = db
        self.parametros = ParametroRepository(db)
        self.bitacora = BitacoraRepository(db)

    def listar(self) -> list[Parametro]:
        return self.parametros.listar()

    def decimal(self, clave: str) -> Decimal:
        return Decimal(self._obtener(clave).valor)

    def entero(self, clave: str) -> int:
        return int(self._obtener(clave).valor)

    def cambiar(self, clave: str, valor: str, usuario: Usuario) -> Parametro:
        parametro = self._obtener(clave)
        nuevo = self._validar(clave, valor)
        if nuevo != parametro.valor:
            self.bitacora.guardar(BitacoraParametro(
                clave=clave, usuario=usuario, valor_anterior=parametro.valor,
                valor_nuevo=nuevo, fecha_hora=reloj.ahora(),
            ))
            parametro.valor = nuevo
        self.db.commit()
        return parametro

    def ver_bitacora(self, clave: str | None) -> list[BitacoraParametro]:
        return self.bitacora.recientes(clave)

    @staticmethod
    def _validar(clave: str, valor: str) -> str:
        if clave == "plazo_maximo_meses":
            if not (valor.isascii() and valor.isdigit() and 1 <= int(valor) <= 600):
                raise DatosInvalidos("El plazo debe ser un entero entre 1 y 600", "valor")
            return str(int(valor))
        try:
            numero = Decimal(valor)
        except InvalidOperation:
            raise DatosInvalidos("El valor debe ser numérico", "valor") from None
        if not numero.is_finite() or numero < 0 or numero >= 1_000_000 or numero != round(numero, 2):
            raise DatosInvalidos("El valor debe ser positivo y tener máximo dos decimales", "valor")
        return f"{numero:.2f}"

    def _obtener(self, clave: str) -> Parametro:
        parametro = self.parametros.obtener(clave)
        if parametro is None:
            raise NoEncontrado(f"No existe el parámetro {clave}", "clave")
        return parametro
