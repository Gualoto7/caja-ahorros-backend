# Reparto de tareas

Es una propuesta: pueden cambiarla. Creen un *issue* en GitHub por cada fila y asígnenlo a su responsable.

| N.º | Tarea | Responsable | Archivos |
|---|---|---|---|
| 1 | Crear el repositorio y documentar requerimientos y diseño | Pedro Gualoto | `README.md`, `docs/`, `.gitignore`, `requirements.txt` |
| 2 | Conexión, errores y seguridad | Pedro Gualoto | `app/core/`, `app/__init__.py` |
| 3 | Modelos de datos | Nivaldo Cantos | `app/models/` |
| 4 | Repositorios | Nivaldo Cantos | `app/repositories/` |
| 5 | Usuarios, perfiles y parámetros | Pedro Gualoto | `seguridad.py` y `comunes.py` en `schemas`; `seguridad.py` en `services` y `controllers`; `controllers/dependencias.py` |
| 6 | Contabilidad y anulaciones | Pedro Gualoto | `contabilidad.py` en `schemas`, `services` y `controllers`; `services/anulacion.py` |
| 7 | Socios, ahorros y aportaciones | Nivaldo Cantos | `socios.py` en `schemas`, `services` y `controllers`; `ahorros.py` en `services` y `controllers` |
| 8 | Créditos y amortización | Nivaldo Cantos | `creditos.py` en `schemas`, `services` y `controllers`; `services/amortizacion.py` |
| 9 | Reportes y tareas diarias | Pedro Gualoto | `reportes.py` en `services` y `controllers`; `services/tareas_diarias.py` |
| 10 | Arranque y datos de prueba | Nivaldo Cantos | `app/main.py`, `app/catalogos.py`, `app/demo.py` |
| 11 | Pruebas de configuración, contabilidad y concurrencia | Pedro Gualoto | `tests/conftest.py`, `tests/__init__.py`, `pytest.ini` y sus pruebas |
| 12 | Pruebas de socios, ahorros y créditos, y prueba de carga | Nivaldo Cantos | Sus pruebas y `scripts/` |

Las carpetas `schemas`, `services` y `controllers` tienen también un `__init__.py`, que se sube con la tarea 5. El proyecto arranca cuando están completas las tareas 1 a 10.

## Tarea 02.04: pruebas unitarias

| N.º | Tarea | Responsable |
|---|---|---|
| 13 | Configurar cobertura y documentar las pruebas | Pedro Gualoto |
| 14 | Probar seguridad, contabilidad, anulaciones y reportes | Pedro Gualoto |
| 15 | Probar modelos, socios, ahorros, créditos y controladores | Nivaldo Cantos |
| 16 | Corregir el límite de crédito | Nivaldo Cantos |

El detalle por archivo está en [PRUEBAS.md](PRUEBAS.md).

## Cómo subir cada tarea

Cada integrante trabaja desde su propia cuenta y sube la parte que revisó. El texto `Closes #7` enlaza el commit con el *issue* 7 y lo cierra.

```bash
git pull
git add app/services/ahorros.py app/services/socios.py
git commit -m "Agrega depósitos y retiros de ahorros. Closes #7"
git push
```

## Puntos para la revisión crítica

Son debilidades reales encontradas en la primera versión.

1. **Límite de crédito**: corregido en la Tarea 02.04. Una prueba unitaria mostró que no descontaba lo que el socio ya debía.
2. **Separación de funciones** (`resolver` en `services/creditos.py`): un analista puede registrar una solicitud y aprobarla él mismo.
3. **Token de consulta** (`token_consulta` en `services/seguridad.py`): no se puede revocar antes de que venza.
4. **Auditoría** (RNF-10): los cambios en tipos de aportación no guardan quién los hizo.
