"""Validaciones reutilizables."""


def cedula_valida(cedula: str) -> bool:
    """Algoritmo módulo 10 de la cédula ecuatoriana (RF-SOC-02).

    >>> cedula_valida("1710034065")
    True
    >>> cedula_valida("1710034064")  # dígito verificador incorrecto
    False
    >>> cedula_valida("9910034065")  # la provincia 99 no existe
    False
    """
    if len(cedula) != 10 or not (cedula.isascii() and cedula.isdigit()):
        return False
    provincia = int(cedula[:2])
    if not (1 <= provincia <= 24 or provincia == 30) or int(cedula[2]) > 5:
        return False
    suma = 0
    for posicion, digito in enumerate(cedula[:9]):
        valor = int(digito) * (2 if posicion % 2 == 0 else 1)
        suma += valor - 9 if valor > 9 else valor
    return (10 - suma % 10) % 10 == int(cedula[9])
