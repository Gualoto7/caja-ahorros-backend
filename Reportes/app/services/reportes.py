"""Reportes sobre las tablas transaccionales (RF-REP-01 a 04)."""
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core import reloj
from app.core.errors import DatosInvalidos, NoEncontrado
from app.models import AsientoContable
from app.models.tipos import EstadoCredito, EstadoCuota, TipoMovimiento
from app.repositories.contabilidad import AsientoRepository
from app.repositories.creditos import ENTREGADOS, CreditoRepository
from app.repositories.socios import CuentaRepository, MovimientoRepository, SocioRepository
from app.schemas.contabilidad import (
    AportacionSocioItem, AportacionTipoItem, AsientoOut, CarteraItem, CarteraOut, DetalleOut,
    HistorialItem, HistorialOut, LibroDiarioOut, ResumenAportacionesOut,
)
from app.services.contabilidad import CERO
from app.services.creditos import saldo_capital

ENCABEZADOS = ["Fecha", "Comprobante", "Descripción", "Código", "Cuenta", "Debe", "Haber"]


def detallar_asiento(asiento: AsientoContable) -> AsientoOut:
    return AsientoOut(
        id=asiento.id, fecha=asiento.fecha, descripcion=asiento.descripcion,
        comprobante=asiento.transaccion.comprobante, estado=asiento.transaccion.estado,
        detalles=[
            DetalleOut(codigo=d.cuenta_contable.codigo, cuenta=d.cuenta_contable.nombre, debe=d.debe, haber=d.haber)
            for d in asiento.detalles
        ],
    )


class ReporteService:
    def __init__(self, db: Session):
        self.asientos = AsientoRepository(db)
        self.creditos = CreditoRepository(db)
        self.socios = SocioRepository(db)
        self.cuentas = CuentaRepository(db)
        self.movimientos = MovimientoRepository(db)

    # --- Libro Diario ---
    def libro_diario(self, desde: date, hasta: date) -> LibroDiarioOut:
        self._validar_rango(desde, hasta)
        asientos = [detallar_asiento(a) for a in self.asientos.entre_fechas(desde, hasta)]
        detalles = [d for a in asientos for d in a.detalles]
        return LibroDiarioOut(
            desde=desde, hasta=hasta, asientos=asientos,
            total_debe=sum((d.debe for d in detalles), CERO),
            total_haber=sum((d.haber for d in detalles), CERO),
        )

    @staticmethod
    def _filas(libro: LibroDiarioOut):
        for a in libro.asientos:
            for d in a.detalles:
                yield a.fecha, a.comprobante, a.descripcion, d.codigo, d.cuenta, d.debe, d.haber

    def libro_diario_excel(self, desde: date, hasta: date) -> bytes:
        libro = self.libro_diario(desde, hasta)
        archivo = Workbook()
        hoja = archivo.active
        hoja.title = "Libro Diario"
        hoja.append(["Libro Diario", f"{desde:%d/%m/%Y} a {hasta:%d/%m/%Y}"])
        hoja.append([])
        hoja.append(ENCABEZADOS)
        for fila in self._filas(libro):
            hoja.append(fila)
            for celda in hoja[hoja.max_row][1:5]:
                celda.data_type = "s"  # un texto que empiece con "=" no se ejecuta como fórmula
        hoja.append([None, None, None, None, "Total", libro.total_debe, libro.total_haber])
        for numero in (1, 3, hoja.max_row):
            for celda in hoja[numero]:
                celda.font = Font(bold=True)
        for fila in hoja.iter_rows(min_row=4, min_col=6, max_col=7):
            for celda in fila:
                celda.number_format = "#,##0.00"
        for columna, ancho in zip("ABCDEFG", (14, 24, 52, 10, 34, 14, 14)):
            hoja.column_dimensions[columna].width = ancho
        hoja.freeze_panes = "A4"
        salida = BytesIO()
        archivo.save(salida)
        return salida.getvalue()

    def libro_diario_pdf(self, desde: date, hasta: date) -> bytes:
        libro = self.libro_diario(desde, hasta)
        estilos = getSampleStyleSheet()
        texto = estilos["BodyText"].clone("celda", fontSize=7.5, leading=9)
        filas = [ENCABEZADOS]
        for fecha, comprobante, descripcion, codigo, cuenta, debe, haber in self._filas(libro):
            filas.append([
                f"{fecha:%d/%m/%Y}", comprobante, Paragraph(escape(descripcion), texto), codigo,
                Paragraph(escape(cuenta), texto), f"{debe:,.2f}", f"{haber:,.2f}",
            ])
        filas.append(["", "", "", "", "Total", f"{libro.total_debe:,.2f}", f"{libro.total_haber:,.2f}"])
        tabla = Table(filas, colWidths=[52, 54, 165, 38, 105, 60, 60], repeatRows=1)
        tabla.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE8E3")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("ALIGN", (5, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        salida = BytesIO()
        documento = SimpleDocTemplate(salida, pagesize=A4, title="Libro Diario", leftMargin=30, rightMargin=30)
        documento.build([
            Paragraph("Libro Diario", estilos["Title"]),
            Paragraph(f"Del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}", estilos["Normal"]),
            Spacer(1, 10), tabla,
        ])
        return salida.getvalue()

    # --- Historial de Ahorros ---
    def historial_ahorros(self, cedula: str, numero: str, desde: date | None, hasta: date | None) -> HistorialOut:
        if desde and hasta:
            self._validar_rango(desde, hasta)
        cuenta = self.cuentas.ahorro(numero)
        if cuenta is None or cuenta.socio.cedula != cedula:
            raise NoEncontrado("La cédula y la cuenta no corresponden")
        return HistorialOut(
            cedula=cedula, socio=f"{cuenta.socio.apellidos} {cuenta.socio.nombres}", cuenta=numero,
            saldo_actual=cuenta.saldo,
            movimientos=[
                HistorialItem(
                    fecha=m.fecha, comprobante=m.transaccion.comprobante, tipo=m.tipo,
                    monto=m.monto, saldo=m.saldo_posterior,
                )
                for m in self.movimientos.historial(cuenta.id, desde, hasta)
            ],
        )

    # --- Cartera de Créditos ---
    def cartera(self, estado: EstadoCredito | None) -> CarteraOut:
        hoy = reloj.hoy()
        items = []
        for credito in self.creditos.filtrar(estado):
            vencidas = [
                c for c in credito.cuotas
                if credito.estado in ENTREGADOS and c.estado != EstadoCuota.PAGADA and c.fecha_vencimiento < hoy
            ]
            items.append(CarteraItem(
                credito_id=credito.id, cedula=credito.socio.cedula,
                socio=f"{credito.socio.apellidos} {credito.socio.nombres}", monto=credito.monto,
                estado=credito.estado, saldo_capital=saldo_capital(credito), cuotas_vencidas=len(vencidas),
                dias_mora=(hoy - vencidas[0].fecha_vencimiento).days if vencidas else 0,
            ))
        return CarteraOut(creditos=items, total_saldo_capital=sum((i.saldo_capital for i in items), CERO))

    # --- Resumen de Aportaciones ---
    def resumen_aportaciones(self) -> ResumenAportacionesOut:
        depositos = {s: total for s, _, total in self.movimientos.aportaciones_por_socio(TipoMovimiento.DEPOSITO)}
        retiros = {s: total for s, _, total in self.movimientos.aportaciones_por_socio(TipoMovimiento.RETIRO)}
        por_socio = []
        for socio_id in depositos:
            socio = self.socios.obtener(socio_id)
            por_socio.append(AportacionSocioItem(
                cedula=socio.cedula, socio=f"{socio.apellidos} {socio.nombres}",
                depositado=depositos[socio_id], retirado=retiros.get(socio_id, CERO),
                saldo=self.cuentas.aportaciones(socio_id).saldo,
            ))
        return ResumenAportacionesOut(
            por_tipo=[
                AportacionTipoItem(tipo=nombre, cantidad=cantidad, total=total)
                for nombre, cantidad, total in self.movimientos.aportaciones_por_tipo()
            ],
            por_socio=sorted(por_socio, key=lambda i: i.socio),
        )

    @staticmethod
    def _validar_rango(desde: date, hasta: date) -> None:
        if desde > hasta:
            raise DatosInvalidos("La fecha inicial no puede ser mayor que la final", "desde")
