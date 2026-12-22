from datetime import date

from fastapi import APIRouter, Response

from app.controllers.dependencias import Reportes, errores, requiere, responder
from app.models.tipos import EstadoCredito, Modulo, Operacion
from app.schemas.comunes import Cedula, NumeroCuenta, ResponseRest
from app.schemas.contabilidad import CarteraOut, HistorialOut, LibroDiarioOut, ResumenAportacionesOut

router = APIRouter(
    prefix="/reportes", tags=["Reportes"], responses=errores(400, 401, 403),
    dependencies=[requiere(Modulo.REPORTES, Operacion.CONSULTAR)],
)

PDF = "application/pdf"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _archivo(contenido: bytes, tipo: str, nombre: str) -> Response:
    return Response(contenido, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


def _documentar(tipo: str) -> dict:
    return {200: {"content": {tipo: {"schema": {"type": "string", "format": "binary"}}}}}


@router.get("/libro-diario", response_model=ResponseRest[LibroDiarioOut], summary="Libro Diario (RF-REP-01)")
def libro_diario(desde: date, hasta: date, servicio: Reportes):
    return responder(LibroDiarioOut, servicio.libro_diario(desde, hasta))


@router.get("/libro-diario/pdf", response_class=Response, responses=_documentar(PDF),
            summary="Libro Diario en PDF (RF-REP-01)")
def libro_diario_pdf(desde: date, hasta: date, servicio: Reportes):
    return _archivo(servicio.libro_diario_pdf(desde, hasta), PDF, f"libro_diario_{desde}_{hasta}.pdf")


@router.get("/libro-diario/excel", response_class=Response, responses=_documentar(EXCEL),
            summary="Libro Diario en Excel (RF-REP-01)")
def libro_diario_excel(desde: date, hasta: date, servicio: Reportes):
    return _archivo(servicio.libro_diario_excel(desde, hasta), EXCEL, f"libro_diario_{desde}_{hasta}.xlsx")


@router.get("/historial-ahorros", response_model=ResponseRest[HistorialOut],
            summary="Historial de Ahorros (RF-REP-02)", responses=errores(404))
def historial_ahorros(
    cedula: Cedula, cuenta: NumeroCuenta, servicio: Reportes, desde: date | None = None, hasta: date | None = None,
):
    return responder(HistorialOut, servicio.historial_ahorros(cedula, cuenta, desde, hasta))


@router.get("/cartera-creditos", response_model=ResponseRest[CarteraOut], summary="Cartera de Créditos (RF-REP-03)")
def cartera(servicio: Reportes, estado: EstadoCredito | None = None):
    return responder(CarteraOut, servicio.cartera(estado))


@router.get("/resumen-aportaciones", response_model=ResponseRest[ResumenAportacionesOut],
            summary="Resumen de Aportaciones (RF-REP-04)")
def resumen_aportaciones(servicio: Reportes):
    return responder(ResumenAportacionesOut, servicio.resumen_aportaciones())
