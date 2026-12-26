"""Los cuatro proveedores del examen. Se dibujaron con las reglas a mano ya cerradas.

Imitan papeles que existen: la factura electrónica clásica, con todos sus rótulos; un ticket angosto;
una hoja apaisada con los títulos arriba y los datos abajo, y la boleta de un servicio, llena de
fechas e importes que no son los que se buscan.
"""

from datetime import date, timedelta
from decimal import Decimal

from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen.canvas import Canvas

from .checks import Supplier
from .layouts import (
    ALL,
    CUSTOMER,
    CUSTOMER_ID,
    GREY,
    HALF_VAT,
    HEIGHT,
    INK,
    VAT,
    WIDTH,
    Layout,
    Paper,
    cbu,
    comma_cents,
    cuit,
    finish_page,
    in_words,
    rule,
    slashes,
    write,
    write_right,
)
from .values import date_of

TICKET_WIDTH, TICKET_HEIGHT = 226, 390  # el rollo de papel de 80 mm


def dashes(day: date) -> str:
    return f"{day:%d-%m-%Y}"


def dots(day: date) -> str:
    return f"{day:%d.%m.%Y}"


def no_thousands(value: Decimal) -> str:
    """1234,56"""
    return f"{value:.2f}".replace(".", ",")


def by_fours(account: str) -> str:
    return " ".join(account[start : start + 4] for start in range(0, len(account), 4))


def paint_official(page: Canvas, layout: Layout, paper: Paper) -> None:
    """La factura electrónica de siempre: muchos rótulos, dos CUIT, impuestos en cero y más fechas."""
    data, issued = paper.data, date_of(paper.data.issued)
    page.setStrokeColor(INK)
    page.setLineWidth(0.8)
    page.rect(40, 650, 515, 140, stroke=1, fill=0)
    page.rect(280, 752, 36, 38, stroke=1, fill=0)
    write(page, 290, 764, "A", 22, bold=True)
    write(page, 283, 742, "COD. 01", 7)
    write(page, 50, 764, data.supplier, 13, bold=True)
    write(page, 50, 712, f"Razón Social: {data.supplier}", 9)
    write(page, 50, 694, "Domicilio Comercial: Ruta 40 km 118", 9)
    write(page, 50, 676, "Condición frente al IVA: IVA Responsable Inscripto", 9)
    write(page, 340, 764, paper.title, 18, bold=True)
    write(page, 340, 742, f"Comp. Nro: {data.number}", 10, bold=True)
    write(page, 340, 726, f"Fecha de Emisión: {data.issued}", 9)
    write(page, 340, 704, f"CUIT: {data.tax_id}", 9)
    write(page, 340, 688, "Ingresos Brutos: 000-000006-0", 9)
    write(page, 340, 672, "Fecha de Inicio de Actividades: 01/03/2011", 9)
    page.rect(40, 622, 515, 22, stroke=1, fill=0)
    start = layout.write_date(issued.replace(day=1))
    write(page, 50, 629, f"Período Facturado Desde: {start} Hasta: {data.issued}", 9)
    write(page, 340, 629, f"Fecha de Vto. para el pago: {data.due}", 9, bold=True)
    write(page, 50, 604, f"CUIT: {CUSTOMER_ID}", 9)
    write(page, 210, 604, f"Apellido y Nombre / Razón Social: {CUSTOMER}", 9)
    write(page, 50, 588, "Condición de venta: Cuenta Corriente", 9)
    page.setFillColor(HexColor("#d9d9d9"))
    page.rect(40, 556, 515, 18, stroke=1, fill=1)
    for x, name in ((46, "Código"), (110, "Producto / Servicio"), (340, "Cantidad")):
        write(page, x, 561, name, 8, bold=True)
    write_right(page, 549, 561, "Subtotal", 8, bold=True)
    y = 540
    for place, item in enumerate(paper.items):
        write(page, 46, y, f"{place + 1:03}", 9)
        write(page, 110, y, item.name, 9)
        write(page, 340, y, f"{item.quantity},00 unidades", 9)
        write_right(page, 549, y, item.price, 9)
        y -= 16
    zero = layout.write_money(Decimal(0))
    rows = [
        ("Importe Neto Gravado", data.net),
        ("IVA 27%", zero),
        *zip((tax[0] for tax in layout.taxes), data.taxes),
        ("Importe Otros Tributos", zero),
        ("Importe Total", data.total),
    ]
    page.setStrokeColor(INK)
    page.rect(40, 150, 515, 130, stroke=1, fill=0)
    for place, (name, value) in enumerate(rows):
        last = place == len(rows) - 1
        write_right(page, 440, 258 - 18 * place, f"{name}: {layout.symbol}", 9, bold=True)
        write_right(page, 545, 258 - 18 * place, value, 11 if last else 9, bold=True)
    write(page, 50, 126, f"CBU para transferencias: {data.account}", 9)
    write_right(page, 545, 104, "CAE N°: 00000000000000", 9, bold=True)
    until = layout.write_date(issued + timedelta(days=10))
    write_right(page, 545, 90, f"Fecha de Vto. de CAE: {until}", 9, bold=True)
    finish_page(page)


def paint_ticket(page: Canvas, layout: Layout, paper: Paper) -> None:
    """Un ticket: angosto, en mayúsculas, con abreviaturas y los importes sin punto de miles."""
    data = paper.data
    page.setPageSize((TICKET_WIDTH, TICKET_HEIGHT))
    page.setFillColor(INK)
    y = TICKET_HEIGHT - 30

    def line(left: str, right: str = "", bold: bool = False) -> None:
        nonlocal y
        page.setFont("Courier-Bold" if bold else "Courier", 8)
        page.drawString(12, y, left)
        page.drawRightString(TICKET_WIDTH - 12, y, right)
        y -= 13

    line(data.supplier, bold=True)
    line(f"C.U.I.T. Nro.: {data.tax_id}")
    line("IVA RESPONSABLE INSCRIPTO")
    line("-" * 42)
    line(f"{paper.title} A", f"Nro. {data.number}", bold=True)
    line(f"FECHA: {data.issued}", "HORA: 10:42")
    line("-" * 42)
    line(CUSTOMER.upper())
    line(f"C.U.I.T. Nro.: {CUSTOMER_ID}")
    line("-" * 42)
    for item in paper.items:
        line(f"{item.quantity} x {item.name.upper()}", item.price)
    line("-" * 42)
    line("SUBT. SIN IMPUESTOS", data.net)
    for (label, *_), value in zip(layout.taxes, data.taxes):
        line(label, value)
    line("TOTAL", f"{layout.symbol} {data.total}", bold=True)
    line("-" * 42)
    line("PAGO POR TRANSFERENCIA")
    line(f"CBU {data.account}")
    finish_page(page, TICKET_WIDTH)


def paint_wide(page: Canvas, layout: Layout, paper: Paper) -> None:
    """Una hoja apaisada: una fila de títulos y, abajo, la fila con los datos."""
    accent, data = HexColor("#0b5c8a"), paper.data
    page.setPageSize((HEIGHT, WIDTH))

    def grid(y: float, columns: list[tuple[float, str, str]]) -> None:
        page.setFillColor(accent)
        page.rect(50, y, HEIGHT - 100, 18, stroke=0, fill=1)
        for x, title, value in columns:
            write(page, x, y + 5, title, 9, bold=True, color=white)
            write(page, x, y - 16, value, 10)

    write(page, 50, 530, paper.title, 24, bold=True, color=accent)
    write_right(page, HEIGHT - 50, 538, data.supplier, 13, bold=True)
    write_right(page, HEIGHT - 50, 522, f"CUIT {data.tax_id}", 9, color=GREY)
    grid(
        480,
        [
            (58, "Número", data.number),
            (200, "Emisión", data.issued),
            (300, "Vencimiento", data.due),
            (410, "Cliente", CUSTOMER),
            (620, "CUIT cliente", CUSTOMER_ID),
        ],
    )
    write(page, 58, 430, "Mercadería", 9, bold=True, color=accent)
    y = 412
    for item in paper.items:
        write(page, 58, y, f"{item.quantity} cajas de {item.name.lower()}")
        write_right(page, 520, y, item.price)
        rule(page, 58, 520, y - 7, HexColor("#dbe5ec"))
        y -= 24
    names = ["Base imponible", *(tax[0] for tax in layout.taxes), "A pagar"]
    values = [data.net, *data.taxes, data.total]
    grid(
        200,
        [(58 + 170 * place, name, value) for place, (name, value) in enumerate(zip(names, values))],
    )
    write(page, 50, 140, f"Importes en {layout.symbol}.", 9)
    write(page, 50, 124, f"Transferencias: CBU {data.account}", 9)
    finish_page(page, HEIGHT)


def paint_service(page: Canvas, layout: Layout, paper: Paper) -> None:
    """La boleta de un servicio: el total arriba de todo, y fechas e importes de otros meses."""
    accent, data, issued = HexColor("#b4236a"), paper.data, date_of(paper.data.issued)
    symbol, day = layout.symbol, layout.write_date
    month_end = issued.replace(day=1) - timedelta(days=1)
    page.setFillColor(accent)
    page.rect(0, 730, WIDTH, HEIGHT - 730, stroke=0, fill=1)
    write(page, 50, 790, data.supplier, 16, bold=True, color=white)
    write(page, 50, 764, f"{paper.title.capitalize()} A N° {data.number}", 11, color=white)
    write(page, 50, 748, f"Emitida el {data.issued}", 9, color=white)
    write(page, 50, 696, f"Hola, {CUSTOMER} (CUIT {CUSTOMER_ID})")
    page.setFillColor(HexColor("#fbe9f1"))
    page.rect(50, 610, 495, 66, stroke=0, fill=1)
    write(page, 64, 654, "Total a pagar", 10, color=GREY)
    write(page, 64, 626, f"{symbol} {data.total}", 20, bold=True, color=accent)
    write(page, 320, 654, "Pagala hasta el", 10, color=GREY)
    write(page, 320, 630, data.due, 13, bold=True)
    start = day(month_end.replace(day=1))
    write(page, 50, 584, f"Período del servicio: {start} al {day(month_end)}", 9)
    write(page, 50, 568, f"Tu próxima boleta llega el {day(issued + timedelta(days=30))}", 9)
    before = layout.write_money(Decimal(18_250) + issued.day * 100)
    write(page, 50, 552, f"El mes pasado pagaste {symbol} {before}. Saldo anterior: 0,00", 9)
    write(page, 50, 514, "El detalle", 12, bold=True, color=accent)
    y = 490
    rows = [(item.name, item.price) for item in paper.items]
    rows += [("Cargos del mes sin impuestos", data.net)]
    rows += zip((tax[0] for tax in layout.taxes), data.taxes)
    for name, value in rows:
        own = value == data.net
        write(page, 50, y, name, bold=own)
        write_right(page, 545, y, f"{symbol} {value}", bold=own)
        rule(page, 50, 545, y - 7, HexColor("#ecd5e0"))
        y -= 22
    write(page, 50, 130, "Cómo pagar", 12, bold=True, color=accent)
    write(page, 50, 112, f"Transferí a la CBU {data.account}, a nombre de {data.supplier}", 9)
    write(page, 50, 98, f"(CUIT {data.tax_id}).", 9)
    finish_page(page)


EXAM = {
    "official": Layout(
        supplier=Supplier("Lácteos Sierra Dormida S.R.L.", cuit(6), "ARS", cbu(6)),
        point="00004",
        first=12_000,
        taxes=(("IVA 21%", VAT, Decimal("0.6")), ("IVA 10.5%", HALF_VAT, Decimal("0.4"))),
        terms=20,
        prices=(60_000, 1_800_000),
        products=(
            "Queso en barra",
            "Leche entera por cajón",
            "Manteca por kilo",
            "Crema de leche",
            "Dulce de leche familiar",
        ),
        paint=paint_official,
        write_date=slashes,
        write_money=comma_cents,
        symbol="$",
    ),
    "ticket": Layout(
        supplier=Supplier("Distribuidora Grano Errante S.A.", cuit(7), "ARS", cbu(7)),
        point="0009",
        first=2_300,
        taxes=(("IVA 21,00%", VAT, ALL),),
        terms=None,
        prices=(8_000, 250_000),
        products=(
            "Café en grano 1 kg",
            "Té en hebras",
            "Yerba mate 500 g",
            "Azúcar en sobres",
            "Filtros de papel",
        ),
        paint=paint_ticket,
        write_date=dashes,
        write_money=no_thousands,
        symbol="$",
        write_name=str.upper,
    ),
    "wide": Layout(
        supplier=Supplier("Importadora Faro Boreal S.A.", cuit(8), "EUR", cbu(8)),
        point="0011",
        first=640,
        taxes=(("IVA 21%", VAT, ALL), ("Percepción IVA 3%", Decimal("0.03"), ALL)),
        terms=45,
        prices=(500, 15_000),
        products=(
            "Aceite de oliva",
            "Chocolate amargo",
            "Especias surtidas",
            "Vinagre balsámico",
            "Aceitunas negras",
        ),
        paint=paint_wide,
        write_date=dots,
        write_money=comma_cents,
        symbol="EUR",
        write_account=by_fours,
    ),
    "service": Layout(
        supplier=Supplier("Conexión Río Tortuga S.A.", cuit(9), "ARS", cbu(9)),
        point="0021",
        first=77_100,
        taxes=(("IVA 21%", VAT, ALL), ("Impuesto interno 4,17%", Decimal("0.0417"), ALL)),
        terms=12,
        prices=(18_000, 95_000),
        products=(
            "Internet 300 megas",
            "Línea fija",
            "Dirección IP fija",
            "Alquiler del equipo",
            "Servicio técnico",
        ),
        paint=paint_service,
        write_date=in_words,
        write_money=comma_cents,
        symbol="$",
    ),
}
