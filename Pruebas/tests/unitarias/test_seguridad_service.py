"""Usuarios, perfiles y bitácora con repositorios simulados."""
from datetime import datetime
from unittest.mock import Mock, create_autospec, patch

import pytest

from app.core.errors import NoAutenticado, NoEncontrado, ReglaIncumplida, SinPermiso
from app.models import Parametro, Perfil, Permiso, Usuario
from app.models.tipos import EstadoUsuario, Modulo, Operacion
from app.repositories.seguridad import (
    BitacoraRepository, ParametroRepository, PerfilRepository, UsuarioRepository,
)
from app.schemas.seguridad import PerfilIn, PermisoIO, UsuarioEditar, UsuarioIn
from app.services import seguridad
from app.services.seguridad import ParametroService, SeguridadService

CEDULA = "1710034065"


@pytest.fixture
def usuario():
    perfil = Perfil(id=1, nombre="Cajero", permisos=[Permiso(modulo=Modulo.SOCIOS, operacion=Operacion.CREAR)])
    return Usuario(id=7, cedula=CEDULA, nombres="Ana", correo="ana@correo.com", clave_hash="hash",
                   perfil=perfil, perfil_id=1, estado=EstadoUsuario.ACTIVO, intentos_fallidos=0)


@pytest.fixture
def servicio(usuario):
    s = SeguridadService(Mock())
    s.usuarios = create_autospec(UsuarioRepository, instance=True)
    s.perfiles = create_autospec(PerfilRepository, instance=True)
    s.usuarios.por_cedula.return_value = usuario
    s.usuarios.obtener.return_value = usuario
    s.perfiles.obtener.return_value = usuario.perfil
    s.perfiles.guardar.side_effect = lambda p: p
    return s


@pytest.fixture
def clave_correcta():
    with patch.object(seguridad, "verificar_clave", return_value=True) as simulada:
        yield simulada


def test_login_correcto_reinicia_intentos_y_devuelve_token_del_usuario(servicio, usuario, clave_correcta):
    usuario.intentos_fallidos = 4
    token = servicio.iniciar_sesion(CEDULA, "clave")
    assert servicio.usuario_del_token(token) is usuario
    assert usuario.intentos_fallidos == 0
    clave_correcta.assert_called_once_with("clave", "hash")
    servicio.db.commit.assert_called_once_with()


def test_login_bloquea_justo_en_el_quinto_fallo(servicio, usuario):
    with patch.object(seguridad, "verificar_clave", return_value=False):
        for intento in range(1, 6):
            assert usuario.estado == EstadoUsuario.ACTIVO
            with pytest.raises(NoAutenticado):
                servicio.iniciar_sesion(CEDULA, "mala")
            assert usuario.intentos_fallidos == intento
    assert usuario.estado == EstadoUsuario.BLOQUEADO
    assert servicio.db.commit.call_count == 5  # cada fallo queda guardado


@pytest.mark.parametrize("estado, mensaje", [
    (EstadoUsuario.BLOQUEADO, "bloqueado"), (EstadoUsuario.INACTIVO, "inactivo"),
])
def test_login_rechaza_usuario_no_activo_aunque_la_clave_sea_correcta(servicio, usuario, clave_correcta, estado, mensaje):
    usuario.estado = estado
    with pytest.raises(SinPermiso, match=mensaje):
        servicio.iniciar_sesion(CEDULA, "clave")


def test_login_no_revela_si_la_cedula_existe(servicio):
    with patch.object(seguridad, "verificar_clave", return_value=False), pytest.raises(NoAutenticado) as mala_clave:
        servicio.iniciar_sesion(CEDULA, "mala")
    servicio.usuarios.por_cedula.return_value = None
    with pytest.raises(NoAutenticado) as no_existe:
        servicio.iniciar_sesion("0926687856", "mala")
    assert str(no_existe.value) == str(mala_clave.value)


def test_un_token_vigente_deja_de_servir_si_inactivan_al_usuario(servicio, usuario, clave_correcta):
    token = servicio.iniciar_sesion(CEDULA, "clave")
    usuario.estado = EstadoUsuario.INACTIVO
    with pytest.raises(NoAutenticado):
        servicio.usuario_del_token(token)


def test_verificar_permiso_exige_el_modulo_y_la_operacion(usuario):
    assert SeguridadService.verificar_permiso(usuario, Modulo.SOCIOS, Operacion.CREAR) is None
    for modulo, operacion in ((Modulo.SOCIOS, Operacion.EDITAR), (Modulo.CREDITOS, Operacion.CREAR)):
        with pytest.raises(SinPermiso):
            SeguridadService.verificar_permiso(usuario, modulo, operacion)


def test_crear_usuario_guarda_la_clave_cifrada(servicio, usuario):
    datos = UsuarioIn(cedula=CEDULA, nombres="Luis", correo="luis@correo.com", perfil_id=1, clave="Segura2026*")
    servicio.usuarios.por_cedula.return_value = None
    with patch.object(seguridad, "cifrar_clave", return_value="cifrada") as cifrar:
        creado = servicio.crear_usuario(datos)
    cifrar.assert_called_once_with("Segura2026*")
    assert (creado.cedula, creado.nombres, creado.clave_hash) == (CEDULA, "Luis", "cifrada")
    assert creado.perfil is usuario.perfil
    servicio.usuarios.guardar.assert_called_once_with(creado)
    servicio.db.commit.assert_called_once_with()


def test_crear_usuario_repetido_no_guarda_nada(servicio):
    datos = UsuarioIn(cedula=CEDULA, nombres="Luis", correo="luis@correo.com", perfil_id=1, clave="Segura2026*")
    with pytest.raises(ReglaIncumplida) as error:
        servicio.crear_usuario(datos)
    assert error.value.campo == "cedula"
    servicio.usuarios.guardar.assert_not_called()
    servicio.db.commit.assert_not_called()


def test_editar_usuario_cambia_la_clave_solo_si_se_envia(servicio, usuario):
    datos = {"nombres": "Ana T.", "correo": "nueva@correo.com", "perfil_id": 1}
    servicio.editar_usuario(7, UsuarioEditar(**datos))
    assert (usuario.nombres, usuario.correo, usuario.clave_hash) == ("Ana T.", "nueva@correo.com", "hash")
    servicio.db.commit.assert_called_once_with()
    with patch.object(seguridad, "cifrar_clave", return_value="otro"):
        servicio.editar_usuario(7, UsuarioEditar(**datos, clave="Segura2026*"))
    assert usuario.clave_hash == "otro"


def test_cambiar_estado_desbloquea_y_reinicia_intentos(servicio, usuario):
    usuario.estado, usuario.intentos_fallidos = EstadoUsuario.BLOQUEADO, 5
    servicio.cambiar_estado(7, True, Usuario(id=1))
    assert (usuario.estado, usuario.intentos_fallidos) == (EstadoUsuario.ACTIVO, 0)
    servicio.db.commit.assert_called_once_with()
    servicio.cambiar_estado(7, False, Usuario(id=1))
    assert usuario.estado == EstadoUsuario.INACTIVO


def test_nadie_se_inactiva_a_si_mismo(servicio, usuario):
    with pytest.raises(ReglaIncumplida):
        servicio.cambiar_estado(7, False, usuario)
    assert usuario.estado == EstadoUsuario.ACTIVO


def test_usuario_o_perfil_inexistente(servicio):
    servicio.usuarios.obtener.return_value = None
    with pytest.raises(NoEncontrado, match="usuario"):
        servicio.cambiar_estado(99, True, Usuario(id=1))
    servicio.perfiles.obtener.return_value = None
    with pytest.raises(NoEncontrado, match="perfil"):
        servicio.cambiar_permisos(99, [], Usuario(id=1))


def test_crear_perfil_quita_permisos_repetidos(servicio):
    servicio.perfiles.por_nombre.return_value = None
    permiso = PermisoIO(modulo="reportes", operacion="consultar")
    perfil = servicio.crear_perfil(PerfilIn(nombre="Auditor", permisos=[permiso, permiso]))
    assert [(p.modulo, p.operacion) for p in perfil.permisos] == [(Modulo.REPORTES, Operacion.CONSULTAR)]
    servicio.db.commit.assert_called_once_with()
    servicio.perfiles.por_nombre.return_value = perfil
    with pytest.raises(ReglaIncumplida):
        servicio.crear_perfil(PerfilIn(nombre="Auditor", permisos=[]))


def test_cambiar_permisos_reemplaza_los_anteriores_y_protege_el_perfil_propio(servicio, usuario):
    nuevo = [PermisoIO(modulo="reportes", operacion="consultar")]
    with pytest.raises(ReglaIncumplida):
        servicio.cambiar_permisos(1, nuevo, usuario)
    assert usuario.perfil.permite(Modulo.SOCIOS, Operacion.CREAR)
    servicio.db.commit.assert_not_called()
    servicio.cambiar_permisos(1, nuevo, Usuario(id=1, perfil_id=2))
    # flush antes de commit: borra los permisos viejos antes de insertar los nuevos
    assert [llamada[0] for llamada in servicio.db.method_calls] == ["flush", "commit"]
    assert not usuario.perfil.permite(Modulo.SOCIOS, Operacion.CREAR)
    assert usuario.perfil.permite(Modulo.REPORTES, Operacion.CONSULTAR)


# --- Parámetros ---
@pytest.fixture
def parametros():
    s = ParametroService(Mock())
    s.parametros = create_autospec(ParametroRepository, instance=True)
    s.bitacora = create_autospec(BitacoraRepository, instance=True)
    s.parametros.obtener.return_value = Parametro(clave="tasa_mora", valor="18.00")
    return s


def test_cambiar_parametro_registra_quien_cuando_y_que_cambio(parametros, usuario):
    momento = datetime(2026, 12, 27, 10, 30)
    with patch.object(seguridad.reloj, "ahora", return_value=momento):
        assert parametros.cambiar("tasa_mora", "20", usuario).valor == "20.00"
    registro = parametros.bitacora.guardar.call_args.args[0]
    assert (registro.clave, registro.valor_anterior, registro.valor_nuevo) == ("tasa_mora", "18.00", "20.00")
    assert registro.usuario is usuario and registro.fecha_hora == momento
    parametros.db.commit.assert_called_once_with()


def test_guardar_el_mismo_valor_no_ensucia_la_bitacora(parametros, usuario):
    parametros.cambiar("tasa_mora", "18", usuario)
    parametros.bitacora.guardar.assert_not_called()


def test_parametro_inexistente(parametros, usuario):
    parametros.parametros.obtener.return_value = None
    with pytest.raises(NoEncontrado):
        parametros.cambiar("no_existe", "1", usuario)
