"""Errores de negocio. Los servicios los lanzan y main.py los convierte en HTTP."""


class ErrorNegocio(Exception):
    codigo = 409

    def __init__(self, mensaje: str, campo: str | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.campo = campo


class DatosInvalidos(ErrorNegocio):
    codigo = 400


class NoAutenticado(ErrorNegocio):
    codigo = 401


class SinPermiso(ErrorNegocio):
    codigo = 403


class NoEncontrado(ErrorNegocio):
    codigo = 404


class ReglaIncumplida(ErrorNegocio):
    codigo = 409


class ErrorContabilizacion(ErrorNegocio):
    """El asiento no se pudo generar o no cuadra (RF-ING-03)."""
    codigo = 409
