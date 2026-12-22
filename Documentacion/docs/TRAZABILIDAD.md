# Trazabilidad entre la SRS, la SDD y el código

Las rutas empiezan con `/api/v1`. Las pruebas llevan el código del requerimiento en su nombre: por ejemplo, `test_apo_03_retiro_y_saldo_insuficiente`.

## Requerimientos funcionales

| Requerimiento | Servicio web | Código |
|---|---|---|
| RF-CFG-01 Usuarios | `/usuarios` | `services/seguridad.py` |
| RF-CFG-02 Perfiles y permisos | `/perfiles` | `services/seguridad.py`, `controllers/dependencias.py` |
| RF-CFG-03 Autenticación y bloqueo | `/auth/login` | `services/seguridad.py` |
| RF-CFG-04 y 05 Plan de cuentas | `/cuentas-contables` | `services/contabilidad.py` |
| RF-CFG-06 y 07 Parámetros y bitácora | `/parametros`, `/parametros/bitacora` | `services/seguridad.py` |
| RF-SOC-01 a 04 y 06 Socios | `/socios` | `services/socios.py`, `core/validadores.py` |
| RF-SOC-05 Cuenta de ahorros | `/socios/{id}/cuentas-ahorro` | `services/socios.py` |
| RF-APO-01 Tipos de aportación | `/tipos-aportacion` | `services/ahorros.py` |
| RF-APO-02 y 03 Ahorros | `/ahorros/depositos`, `/ahorros/retiros` | `services/ahorros.py` |
| RF-APO-04 y 05 Aportaciones | `/aportaciones/depositos`, `/aportaciones/retiros` | `services/ahorros.py` |
| RF-APO-06 Servicio web | `/consulta` | `services/ahorros.py` |
| RF-CRE-01 y 02 Solicitud y rechazo automático | `/creditos` | `services/creditos.py` |
| RF-CRE-03 Aprobación | `/creditos/{id}/resolucion` | `services/creditos.py` |
| RF-CRE-04 Amortización | `/creditos/{id}` | `services/amortizacion.py` |
| RF-CRE-05 Entrega | `/creditos/{id}/entrega` | `services/creditos.py` |
| RF-CRE-06 Pago y mora | `/creditos/{id}/proximo-pago`, `/creditos/{id}/pagos` | `services/creditos.py` |
| RF-CRE-07 Estado diario | `/creditos/actualizar-estados` | `services/tareas_diarias.py`, `models/creditos.py` |
| RF-ING-01 a 03 Diario y asientos | `/transacciones` | `services/contabilidad.py` |
| RF-ING-04 Anulación | `/transacciones/{id}/anulacion` | `services/anulacion.py` |
| RF-REP-01 Libro Diario | `/reportes/libro-diario`, `/pdf`, `/excel` | `services/reportes.py` |
| RF-REP-02 a 04 Otros reportes | `/reportes/historial-ahorros`, `/cartera-creditos`, `/resumen-aportaciones` | `services/reportes.py` |

## Requerimientos no funcionales

| Requerimiento | Estado |
|---|---|
| RNF-01 y 02 Rendimiento | Medido con `scripts/prueba_carga.py`. Cumple |
| RNF-03 Seguridad | Contraseñas con bcrypt. **HTTPS se configura al desplegar**: el servidor local usa HTTP |
| RNF-04 Token del servicio web | Implementado, con errores 400, 401 y 404 |
| RNF-05 Transacciones | Implementado. Hay una prueba de reversión y una de retiros simultáneos |
| RNF-07 Respaldo | Copia diaria de SQLite, guardada 30 días |
| RNF-10 Auditoría | Usuario, fecha y hora en transacciones, aprobaciones y parámetros. Los cambios en tipos de aportación y plan de cuentas no guardan autor |
| RNF-06, 08 y 09 | No se verifican en el backend: dependen del despliegue y de la interfaz |

## Decisiones donde la SRS no define el detalle

| Tema | Decisión |
|---|---|
| Fórmula de mora | Capital vencido × tasa anual de mora × días ÷ 360 |
| Pago de cuota | Se paga la cuota completa más su mora. No hay pagos parciales |
| Vencimientos | Se recalculan desde la fecha de entrega del crédito |
| Socio inactivo con deuda | Puede pagar sus cuotas, porque no es una operación nueva |
| Monto de una aportación | Si no se indica, se usa el del tipo de aportación |
| Tasas y límites | Son valores de ejemplo. La gerencia debe confirmarlos |
| Interés de ahorros | La tasa se guarda en la cuenta, pero no se acredita: ningún requerimiento lo pide |

## Diferencias con la SDD

| Elemento | Motivo |
|---|---|
| `cuenta_contable.activa` y `cuenta.tasa_interes` | Están en el diagrama de clases, pero faltan en el entidad-relación |
| `credito.transaccion_entrega_id` | Campo nuevo. Permite ubicar el crédito al anular su entrega |
| Paso de Vigente a Aprobado | No está en el diagrama de estados. Ocurre solo al anular la entrega de un crédito sin pagos |
| Paso de Cancelado a Vigente o EnMora | No está en el diagrama de estados. Ocurre solo al anular un pago |
| Rechazo automático | Se guarda en `aprobacion` con el resultado «Rechazo automático» y el motivo |
