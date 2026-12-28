# Caja de Ahorros API

Backend del Sistema de Gestión de una Caja de Ahorros. Tareas 02.03 y 02.04 de Ingeniería de Software, Universidad Politécnica Salesiana.

**Integrantes:** Pedro Gualoto y Nivaldo Cantos

| Documento | Contenido |
|---|---|
| [SRS](docs/SRS_Tarea_02_01.docx) | 34 requerimientos funcionales y 10 no funcionales |
| [SDD](docs/SDD_Tarea_02_02.pdf) | Arquitectura, clases, base de datos, secuencias y estados |
| [Trazabilidad](docs/TRAZABILIDAD.md) | Dónde está cada requerimiento, y decisiones de implementación |
| [Pruebas](docs/PRUEBAS.md) | Pruebas unitarias, cobertura y reparto |
| [Tareas](docs/TAREAS.md) | Reparto del trabajo por integrante |

## Requerimientos

| Módulo | Qué permite | Requerimientos |
|---|---|---|
| Configuración | Usuarios, perfiles, plan de cuentas y parámetros | RF-CFG-01 a 07 |
| Socios | Registro de socios y apertura de cuentas | RF-SOC-01 a 06 |
| Aportaciones y ahorros | Depósitos, retiros y servicio web de consulta | RF-APO-01 a 06 |
| Créditos | Solicitud, aprobación, amortización, entrega y pagos | RF-CRE-01 a 07 |
| Ingresos y egresos | Diario de la caja, asientos automáticos y anulaciones | RF-ING-01 a 04 |
| Reportes | Libro Diario, ahorros, cartera y aportaciones | RF-REP-01 a 04 |

## Ejecutar

Requiere Python 3.11 o superior.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux o macOS
pip install -r requirements.txt
python -m app.demo              # crea la base y los usuarios de prueba
uvicorn app.main:app --reload
```

Swagger queda en <http://127.0.0.1:8000/docs>.

## Usuarios de prueba

La contraseña de todos es `Caja2026*`. Son datos públicos de demostración: no se deben usar en un sistema real.

| Perfil | Cédula | Qué hace |
|---|---|---|
| Administrador | 1700000001 | Usuarios, perfiles, parámetros y tokens |
| Cajero | 1700000019 | Socios, depósitos, retiros, entregas y pagos |
| Analista de crédito | 1700000027 | Aprueba o rechaza créditos |
| Contador | 1700000035 | Plan de cuentas, diario y anulaciones |
| Gerente | 1700000043 | Consultas y reportes |

`python -m app.demo` muestra también la cédula y la cuenta de un socio de prueba.

## Probar en Swagger

1. Pulse **Authorize**. En «Personal de la caja», escriba la cédula en `username` y la contraseña en `password`.
2. Como Cajero, haga un retiro en `POST /api/v1/ahorros/retiros`.
3. Pida un retiro mayor al saldo: responde 409 «Saldo insuficiente».
4. Entre como Contador y vea el asiento en `GET /api/v1/transacciones/{id}`.
5. Para el servicio web, el Administrador genera un token en `POST /api/v1/tokens-consulta`. Péguelo en **Authorize**, sección «Servicio web de consulta», y use `GET /api/v1/consulta`.

## Arquitectura

```mermaid
flowchart LR
    A[Cliente o Swagger] --> B[Controlador]
    B --> C[Servicio]
    C --> D[Repositorio]
    D --> E[(Base de datos)]
```

El saldo, el movimiento y el asiento contable se guardan en una sola transacción: si algo falla, se revierte todo.

| Carpeta | Responsabilidad |
|---|---|
| `app/controllers` | Rutas HTTP, permisos y documentación. Sin reglas de negocio |
| `app/services` | Reglas de negocio y control de la transacción (`commit`) |
| `app/repositories` | Consultas a la base de datos |
| `app/models` | Entidades y sus relaciones |
| `app/schemas` | Datos de entrada y salida, y sus validaciones |
| `app/core` | Conexión, seguridad, errores y configuración |

Las respuestas usan la estructura de la figura 1 de la tarea: `{"data": [...], "errors": [...]}`. La excepción es `/consulta`, que devuelve el JSON definido en la SRS.

## Tareas por integrante

| Integrante | Responsable de |
|---|---|
| Pedro Gualoto | Documentación, conexión y seguridad, configuración, contabilidad, anulaciones y reportes |
| Nivaldo Cantos | Modelos, repositorios, socios, ahorros, créditos y datos de prueba |

El detalle, con los archivos de cada tarea, está en [docs/TAREAS.md](docs/TAREAS.md).

## Pruebas

```bash
python -m pytest                 # 240 pruebas: 191 unitarias y de doctest, y 49 de integración
python scripts/prueba_carga.py   # rendimiento con 5.000 socios
```

Las pruebas unitarias cubren el 70,7 % de los métodos y, junto con las de integración, el 96,1 %. Los comandos y el detalle están en [docs/PRUEBAS.md](docs/PRUEBAS.md).

Resultado de la prueba de carga en un equipo de 2 núcleos, con 20 usuarios simultáneos:

| Consulta | p95 medido | Límite de la SRS |
|---|---|---|
| Servicio web de consulta | 140 ms | 2 s |
| Socio y saldo | 186 ms | 3 s |
| Búsqueda por apellido | 390 ms | 3 s |
| Historial de movimientos | 212 ms | 3 s |

## Configuración

Se hace con variables de entorno. Todas son opcionales.

| Variable | Valor por defecto | Uso |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./caja_ahorros.db` | Base de datos. Solo se ha probado con SQLite |
| `SECRET_KEY` | Aleatoria en cada inicio | Firma los tokens. Si no se fija, las sesiones se cierran al reiniciar |
| `MINUTOS_TOKEN` | `60` | Duración de la sesión |
| `DIAS_TOKEN_CONSULTA` | `30` | Duración del token del servicio web |
| `CARPETA_RESPALDOS` | `respaldos` | Copias diarias, que se conservan 30 días |

## Uso de IA

El código inicial fue generado con Claude (Anthropic). La declaración y la revisión crítica están en el anexo del documento de la tarea.
