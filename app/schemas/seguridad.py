from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.models.tipos import EstadoUsuario, Modulo, Operacion
from app.schemas.comunes import Cedula, Correo, Entrada, Salida, Texto


def _limite_bcrypt(clave: str) -> str:
    if len(clave.encode()) > 72:
        raise ValueError("La contraseña no puede superar 72 bytes")
    return clave


Clave = Annotated[str, Field(min_length=8, examples=["Segura2026*"]), AfterValidator(_limite_bcrypt)]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenConsultaIn(Entrada):
    aplicacion: Texto = Field(max_length=60, examples=["App móvil de socios"])


class TokenConsultaOut(BaseModel):
    token: str
    vence_en_dias: int


class PermisoIO(Salida):
    modulo: Modulo
    operacion: Operacion


class PerfilIn(Entrada):
    nombre: Texto = Field(max_length=50, examples=["Auditor"])
    permisos: list[PermisoIO]


class PermisosIn(Entrada):
    permisos: list[PermisoIO]


class PerfilOut(Salida):
    id: int
    nombre: str
    permisos: list[PermisoIO]


class UsuarioIn(Entrada):
    cedula: Cedula
    nombres: Texto = Field(max_length=120, examples=["Ana Torres"])
    correo: Correo
    perfil_id: int
    clave: Clave


class UsuarioEditar(Entrada):
    nombres: Texto = Field(max_length=120)
    correo: Correo
    perfil_id: int
    clave: Clave | None = Field(None, description="Solo si se quiere cambiar la contraseña")


class EstadoUsuarioIn(Entrada):
    activo: bool = Field(description="true activa o desbloquea; false inactiva")


class UsuarioOut(Salida):
    id: int
    cedula: str
    nombres: str
    correo: str
    estado: EstadoUsuario
    perfil: PerfilOut


class ParametroIn(Entrada):
    valor: Texto = Field(max_length=50, examples=["16.00"])


class ParametroOut(Salida):
    clave: str
    valor: str


class UsuarioBreve(Salida):
    id: int
    nombres: str


class BitacoraOut(Salida):
    clave: str
    valor_anterior: str
    valor_nuevo: str
    fecha_hora: datetime
    usuario: UsuarioBreve
