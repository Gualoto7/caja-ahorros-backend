"""Solicitud, aprobación, entrega y cobro de créditos (RF-CRE-01 a 07)."""
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import reloj
from app.core.errors import DatosInvalidos, NoEncontrado, ReglaIncumplida, SinPermiso
from app.models import Aprobacion, Credito, Cuota, PagoCuota, Socio, Usuario
from app.models.tipos import (
    EstadoCredito, EstadoCuota, ResultadoAprobacion, TipoMovimiento, TipoTransaccion,
)
from app.repositories.creditos import ENTREGADOS, CreditoRepository, PagoCuotaRepository
from app.repositories.socios import CuentaRepository, SocioRepository
from app.schemas.creditos import (
    ActualizacionOut, EntregaIn, PagoIn, ProximoPagoOut, ReciboOut, ResolucionIn, SolicitudIn,
)
from app.services.ahorros import AhorroService, exigir_activo
from app.services.amortizacion import calcular_mora, sumar_meses, tabla_francesa
from app.services.contabilidad import CAJA, CARTERA, CERO, INTERES_CREDITOS, INTERES_MORA, ContabilidadService
from app.services.seguridad import ParametroService

PERFIL_ANALISTA = "Analista de crédito"


class CreditoService:
    def __init__(self, db: Session):
        self.db = db
        self.creditos = CreditoRepository(db)
        self.pagos = PagoCuotaRepository(db)
        self.socios = SocioRepository(db)
        self.cuentas = CuentaRepository(db)
        self.parametros = ParametroService(db)
        self.contabilidad = ContabilidadService(db)
        self.ahorros = AhorroService(db)

    def solicitar(self, datos: SolicitudIn, usuario: Usuario) -> Credito:
        socio = self.socios.por_cedula(datos.cedula)
        if socio is None:
            raise NoEncontrado("El socio no existe", "cedula")
        credito = self.creditos.guardar(Credito(
            socio=socio, monto=datos.monto, plazo_meses=datos.plazo_meses, destino=datos.destino,
            tasa_anual=self.parametros.decimal("tasa_interes_creditos"),
            estado=EstadoCredito.SOLICITADO, fecha_solicitud=reloj.hoy(),
        ))
        motivos = self._motivos_rechazo(socio, datos)
        if motivos:
            credito.estado = EstadoCredito.RECHAZADO
            self._resolver(credito, ResultadoAprobacion.RECHAZO_AUTOMATICO, "; ".join(motivos), usuario)
        else:
            # Comprueba desde la solicitud que la tabla se puede calcular.
            tabla_francesa(credito.monto, credito.tasa_anual, credito.plazo_meses, reloj.hoy())
        self.db.commit()
        return credito

    def _motivos_rechazo(self, socio: Socio, datos: SolicitudIn) -> list[str]:
        motivos = []
        if not socio.activo:
            motivos.append("El socio está inactivo")
        if self.creditos.tiene_mora(socio.id, reloj.hoy()):
            motivos.append("El socio tiene cuotas en mora")
        plazo_maximo = self.parametros.entero("plazo_maximo_meses")
        if datos.plazo_meses > plazo_maximo:
            motivos.append(f"El plazo supera el máximo de {plazo_maximo} meses")
        limite = self.parametros.decimal("factor_maximo_credito") * self.cuentas.total_socio(socio.id)
        # Los ahorros que ya respaldan otro crédito no se cuentan dos veces.
        limite -= sum(saldo_capital(c) for c in self.creditos.filtrar(socio_id=socio.id))
        if datos.monto > limite:
            motivos.append(f"El monto supera el límite de {limite:.2f}")
        return motivos

    def resolver(self, id_: int, datos: ResolucionIn, usuario: Usuario) -> Credito:
        if usuario.perfil.nombre != PERFIL_ANALISTA:
            raise SinPermiso("Solo un Analista de crédito puede aprobar o rechazar solicitudes")
        credito = self._credito(id_, EstadoCredito.SOLICITADO)
        if datos.aprobar:
            credito.estado = EstadoCredito.APROBADO
            resultado = ResultadoAprobacion.APROBADO
            filas = tabla_francesa(credito.monto, credito.tasa_anual, credito.plazo_meses, reloj.hoy())
            credito.cuotas = [Cuota(**vars(fila)) for fila in filas]
        else:
            credito.estado = EstadoCredito.RECHAZADO
            resultado = ResultadoAprobacion.RECHAZADO
        self._resolver(credito, resultado, datos.observacion, usuario)
        self.db.commit()
        return credito

    def _resolver(
        self, credito: Credito, resultado: ResultadoAprobacion, observacion: str, usuario: Usuario
    ) -> None:
        credito.aprobacion = Aprobacion(
            usuario=usuario, resultado=resultado, observacion=observacion, fecha_hora=reloj.ahora()
        )

    def entregar(self, id_: int, datos: EntregaIn, usuario: Usuario) -> Credito:
        credito = self._credito(id_, EstadoCredito.APROBADO)
        exigir_activo(credito.socio)
        referencia = f"Crédito {credito.id}"
        if datos.forma == "cuenta":
            if datos.numero_cuenta is None:
                raise DatosInvalidos("Indique la cuenta de ahorros de destino", "numero_cuenta")
            cuenta = self.cuentas.ahorro(datos.numero_cuenta, bloquear=True)
            if cuenta is None or cuenta.socio_id != credito.socio_id:
                raise NoEncontrado("La cuenta de ahorros no pertenece al socio", "numero_cuenta")
            transaccion = self.ahorros.ingresar(
                cuenta, credito.monto, TipoTransaccion.ENTREGA_CUENTA, referencia, usuario,
                tipo_movimiento=TipoMovimiento.CREDITO,
            ).transaccion
        else:
            transaccion = self.contabilidad.registrar(
                TipoTransaccion.ENTREGA_EFECTIVO, credito.monto, referencia, usuario
            )
        credito.transaccion_entrega_id = transaccion.id
        for cuota in credito.cuotas:  # el plazo corre desde la entrega
            cuota.fecha_vencimiento = sumar_meses(reloj.hoy(), cuota.numero)
        credito.estado = EstadoCredito.VIGENTE
        self.db.commit()
        return credito

    # --- Pagos ---
    def proximo_pago(self, id_: int) -> ProximoPagoOut:
        return self._calcular_pago(self._credito(id_, *ENTREGADOS))

    def _calcular_pago(self, credito: Credito) -> ProximoPagoOut:
        cuota = credito.cuota_pendiente
        dias, mora = calcular_mora(
            cuota.capital, self.parametros.decimal("tasa_mora"), cuota.fecha_vencimiento, reloj.hoy()
        )
        return ProximoPagoOut(
            numero_cuota=cuota.numero, fecha_vencimiento=cuota.fecha_vencimiento, dias_mora=dias,
            valor_cuota=cuota.valor_cuota, interes_mora=mora, total=cuota.valor_cuota + mora,
        )

    def pagar(self, id_: int, datos: PagoIn, usuario: Usuario) -> ReciboOut:
        """Un socio inactivo sí puede pagar: cumple una deuda, no abre una operación nueva."""
        credito = self._credito(id_, *ENTREGADOS)
        cuota = credito.cuota_pendiente
        pago = self._calcular_pago(credito)
        if datos.monto != pago.total:
            raise ReglaIncumplida(
                f"El valor a pagar de la cuota {cuota.numero} es {pago.total:.2f}", "monto"
            )
        transaccion = self.contabilidad.registrar(
            TipoTransaccion.PAGO_CUOTA, pago.total,
            datos.referencia or f"Crédito {credito.id}, cuota {cuota.numero}", usuario,
            partidas=[
                (CAJA, pago.total, CERO),
                (CARTERA, CERO, cuota.capital),
                (INTERES_CREDITOS, CERO, cuota.interes),
                (INTERES_MORA, CERO, pago.interes_mora),
            ],
        )
        self.pagos.guardar(PagoCuota(
            cuota=cuota, transaccion=transaccion, fecha=reloj.hoy(),
            monto=pago.total, interes_mora=pago.interes_mora,
        ))
        cuota.estado = EstadoCuota.PAGADA
        credito.actualizar_estado(reloj.hoy())
        self.db.commit()
        return ReciboOut(
            recibo=transaccion.comprobante, transaccion_id=transaccion.id,
            fecha_hora=transaccion.fecha_hora, credito_id=credito.id, numero_cuota=cuota.numero,
            capital=cuota.capital, interes=cuota.interes, interes_mora=pago.interes_mora,
            total=pago.total, saldo_capital=cuota.saldo, estado_credito=credito.estado,
            usuario=usuario.nombres,
        )

    # --- Consultas y tarea diaria ---
    def listar(self, estado: EstadoCredito | None, cedula: str | None) -> list[Credito]:
        socio_id = None
        if cedula:
            socio = self.socios.por_cedula(cedula)
            if socio is None:
                raise NoEncontrado("El socio no existe", "cedula")
            socio_id = socio.id
        return self.creditos.filtrar(estado, socio_id)

    def obtener(self, id_: int) -> Credito:
        return self._credito(id_)

    def actualizar_estados(self) -> ActualizacionOut:
        creditos = self.creditos.entregados()
        modificados = 0
        for credito in creditos:
            anterior = credito.estado
            credito.actualizar_estado(reloj.hoy())
            modificados += credito.estado != anterior
        self.db.commit()
        return ActualizacionOut(creditos_revisados=len(creditos), creditos_modificados=modificados)

    def _credito(self, id_: int, *estados: EstadoCredito) -> Credito:
        credito = self.creditos.bloqueado(id_) if estados else self.creditos.obtener(id_)
        if credito is None:
            raise NoEncontrado("El crédito no existe")
        if estados and credito.estado not in estados:
            raise ReglaIncumplida(f"La operación no es posible: el crédito está {credito.estado}")
        return credito


def saldo_capital(credito: Credito) -> Decimal:
    """Capital que falta por cobrar de un crédito entregado."""
    if credito.estado not in ENTREGADOS:
        return CERO
    return sum((c.capital for c in credito.cuotas if c.estado != EstadoCuota.PAGADA), CERO)
