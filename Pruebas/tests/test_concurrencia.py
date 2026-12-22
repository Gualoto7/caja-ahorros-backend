from concurrent.futures import ThreadPoolExecutor


def test_rnf_05_retiros_simultaneos_no_duplican_el_saldo(caja):
    """20 retiros de 10 a la vez sobre un saldo de 100: solo 10 pueden pasar."""
    socio = caja.socio()
    cuenta = caja.cuenta(socio, 100)
    with ThreadPoolExecutor(20) as hilos:
        codigos = list(hilos.map(
            lambda _: caja.pedir("POST", "/ahorros/retiros", json={"numero_cuenta": cuenta, "monto": 10}).status_code,
            range(20),
        ))
    assert (codigos.count(201), codigos.count(409)) == (10, 10)
    assert caja.saldo(socio, cuenta) == 0
