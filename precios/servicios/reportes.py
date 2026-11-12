"""RF-05: exportación de reportes en Excel (análisis) y PDF (ejecutivo)."""
from io import BytesIO

from django.utils import timezone
from django.utils.html import escape
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ENCABEZADOS = [
    "SKU",
    "Producto",
    "Precio propio",
    "Competidor",
    "Precio competidor",
    "Envío",
    "Total competidor",
    "Brecha %",
    "Estado URL",
    "Última captura",
]


def _clp(valor):
    return "-" if valor is None else "$" + f"{valor:,}".replace(",", ".")


def _sanitizar_celda(valor):
    """Evita inyección de fórmulas en Excel (CSV/Formula Injection, OWASP A03):
    un texto que empieza con =, +, - o @ se guarda como texto literal."""
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@"):
        return "'" + valor
    return valor


def filas_reporte(datos):
    for fila in datos["filas"]:
        competidores = fila["competidores"] or [None]
        for c in competidores:
            yield [
                fila["sku"],
                fila["nombre"],
                fila["precio_propio"],
                c["competidor"] if c else "",
                c["precio_producto"] if c else None,
                c["costo_envio"] if c else None,
                c["precio_total"] if c else None,
                float(c["brecha_pct"]) if c and c["brecha_pct"] is not None else None,
                c["estado_url_texto"] if c else "",
                timezone.localtime(c["fecha"]).strftime("%d-%m-%Y %H:%M") if c and c["fecha"] else "",
            ]


def generar_excel(datos):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Comparación de precios"
    hoja.append(ENCABEZADOS)
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F3A5F")
        celda.alignment = Alignment(horizontal="center")
    for fila in filas_reporte(datos):
        hoja.append([_sanitizar_celda(v) for v in fila])
    for col in (3, 5, 6, 7):
        for celda in hoja.iter_rows(min_row=2, min_col=col, max_col=col):
            celda[0].number_format = '"$"#,##0'
    for i, ancho in enumerate([12, 32, 14, 18, 16, 10, 16, 10, 18, 17], start=1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho
    hoja.freeze_panes = "A2"
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def generar_pdf(datos, usuario=""):
    salida = BytesIO()
    doc = SimpleDocTemplate(
        salida, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm,
        title="Reporte de precios", author="Sistema Inteligente de Precios",
    )
    estilos = getSampleStyleSheet()
    ahora = timezone.localtime().strftime("%d-%m-%Y %H:%M")
    contenido = [
        Paragraph("Sistema Inteligente de Precios — Reporte ejecutivo", estilos["Title"]),
        Paragraph(
            f"Generado el {ahora} por {escape(usuario) or 'sistema'}. Productos: {datos['total_productos']} · "
            f"En riesgo (brecha sobre umbral): {datos['en_riesgo']} · URLs con problema: {datos['urls_con_problema']}",
            estilos["Normal"],
        ),
        Spacer(1, 0.4 * cm),
    ]
    tabla = [ENCABEZADOS[:-1]]
    alertas = []
    for i, f in enumerate(filas_reporte(datos), start=1):
        brecha = "-" if f[7] is None else f"{f[7]:.2f} %"
        tabla.append([f[0], Paragraph(escape(f[1]), estilos["BodyText"]), _clp(f[2]), f[3], _clp(f[4]), _clp(f[5]), _clp(f[6]), brecha, f[8]])
        if f[7] is not None and f[7] > 0:
            alertas.append(i)
    t = Table(tabla, repeatRows=1, colWidths=[2.2 * cm, 6 * cm, 2.6 * cm, 3.2 * cm, 2.8 * cm, 2 * cm, 2.8 * cm, 2 * cm, 3 * cm])
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8CED6")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F5F8")]),
    ]
    for i in alertas:  # competidor más barato que nosotros
        estilo.append(("TEXTCOLOR", (7, i), (7, i), colors.HexColor("#B42318")))
    t.setStyle(TableStyle(estilo))
    contenido.append(t)
    contenido.append(Spacer(1, 0.3 * cm))
    contenido.append(
        Paragraph(
            "Brecha % = (precio propio − precio total competidor) / precio propio × 100. "
            "Positiva (en rojo): el competidor es más barato.",
            estilos["Italic"],
        )
    )
    doc.build(contenido)
    return salida.getvalue()
