# Pruebas unitarias y cobertura (Tarea 02.04)

## Ejecutar

```bash
pip install -r requirements.txt

coverage run -m pytest tests/unitarias app   # solo pruebas unitarias y doctest
coverage report                              # cobertura por archivo
coverage json
python scripts/cobertura_metodos.py          # cobertura por métodos, mínimo 60 %
coverage html                                # reporte en htmlcov/index.html
```

Para incluir también las pruebas de integración, use `coverage run -m pytest`.

## Resultado

| Medida | Solo unitarias | Todas las pruebas |
|---|---|---|
| Métodos cubiertos | 164 de 232 (70,7 %) | 223 de 232 (96,1 %) |
| Líneas y ramas | 90 % | 97 % |

Un método cuenta como cubierto si se ejecutó al menos una línea de su cuerpo, igual que en JaCoCo.

Los repositorios casi no aparecen en las unitarias porque ahí se simulan. Sus consultas se comprueban en las pruebas de integración, con una base SQLite temporal.

## Herramientas

| Herramienta | Uso |
|---|---|
| `pytest` | Casos con parámetros y datos preparados (*fixtures*) |
| `unittest` | `test_modelos.py`, `test_amortizacion.py` y `test_validadores_seguridad.py` |
| `unittest.mock` | Simula repositorios, contabilidad y reloj para aislar cada servicio |
| `doctest` | Ejemplos dentro de `validadores.py` y `amortizacion.py` |
| `coverage.py` | Medición y límite mínimo, en `.coveragerc` |

## Reparto

| Archivo de `tests/unitarias` | Qué verifica | Responsable |
|---|---|---|
| `test_validadores_seguridad.py` | Cédula, contraseñas, tokens y valores de parámetros | Pedro Gualoto |
| `test_seguridad_service.py` | Bloqueo al quinto intento, permisos y bitácora | Pedro Gualoto |
| `test_contabilidad_service.py` | Cuentas de cada asiento, cuadre y plan de cuentas | Pedro Gualoto |
| `test_anulacion_service.py` | Reversos de saldo, pagos y entregas | Pedro Gualoto |
| `test_reportes_service.py` | Totales, mora, Excel y PDF | Pedro Gualoto |
| `test_modelos.py` | Saldos, estados del crédito y cuadre del asiento | Nivaldo Cantos |
| `test_amortizacion.py` | Tabla francesa, vencimientos y mora | Nivaldo Cantos |
| `test_ahorros_service.py` | Depósitos, retiros y aportaciones | Nivaldo Cantos |
| `test_socios_service.py` | Registro de socios y apertura de cuentas | Nivaldo Cantos |
| `test_creditos_service.py` | Solicitud, aprobación, entrega y pagos | Nivaldo Cantos |
| `test_controladores.py` | Permiso exacto y datos de cada ruta | Nivaldo Cantos |

## Defecto encontrado

`test_el_limite_descuenta_lo_que_el_socio_ya_debe` falló con el código de la Tarea 02.03: un socio podía respaldar varios créditos con los mismos ahorros. Se corrigió en `_motivos_rechazo`, de `app/services/creditos.py`, restando el capital pendiente.

## Comprobar que una prueba sirve

La cobertura dice qué código se ejecutó, no si la prueba detecta errores. Para saberlo, se cambia una línea a propósito y se mira si alguna prueba falla:

1. En `actualizar_estados`, de `app/services/creditos.py`, cambie `!=` por `==`.
2. Ejecute `python -m pytest tests/unitarias/test_creditos_service.py`. Debe fallar `test_actualizar_estados_cuenta_solo_los_que_cambian`.
3. Deshaga el cambio.

Se repitió este procedimiento de forma automática con 255 cambios en servicios, modelos y seguridad. La primera versión de las pruebas detectó 226. Tras reforzarlas, detectan 254: el restante solo quita el estilo de la tabla del PDF.
