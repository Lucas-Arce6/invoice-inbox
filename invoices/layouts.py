"""Los proveedores inventados y el diseño de factura de cada uno.

Cada diseño dibuja lo mismo de otra manera, como pasa con los proveedores de verdad: una tabla
prolija, los rótulos por un lado y los datos por otro, una carta, y una factura en dólares. Ninguna
empresa existe: los CUIT son de número muy bajo y las cuentas, de un banco que no hay.
"""

import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from .checks import Reading, Supplier
from .values import MONTHS

WIDTH, HEIGHT = A4
# Septiembre está dos veces: al revés, queda la primera forma.
MONTH_NAMES = {number: name.lower() for name, number in reversed(MONTHS.items())}
INK, GREY = HexColor("#1c1f24"), HexColor("#6b7280")


def cuit(body: int) -> str:
    """Un CUIT de empresa con su dígito de control. Se usan números bajísimos, que nadie tiene."""
    digits = f"30{body:08}"
    total = sum(int(d) * weight for d, weight in zip(digits, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)))
    control = (11 - total % 11) % 11
    if control == 10:
        raise ValueError(f"a {body} no le corresponde un CUIT que empiece con 30: probá otro")
    return f"30-{body:08}-{control}"


def cbu(body: int) -> str:
    """22 cifras con forma de cuenta. El banco 000 no existe."""
    return f"{body:08}{body * 7919 + 13:014}"


class Labels(NamedTuple):
    """Los rótulos de la tabla prolija, en el idioma del que factura."""

    invoice: str
    quote: str
    notice: str
    customer: str
    tax_id: str
    number: str
    issued: str
    due: str
    to: str
    customer_id: str
    heads: tuple[str, str, str]
    net: str
    pay: str


SPANISH = Labels(
    invoice="FACTURA",
    quote="PRESUPUESTO",
    notice="Documento de prueba, sin valor fiscal",
    customer="Mercado Siete Puentes S.A.",
    tax_id="CUIT",
    number="N°",
    issued="Fecha de emisión",
    due="Vencimiento",
    to="Cliente",
    customer_id="CUIT cliente",
    heads=("Cant.", "Detalle", "Importe"),
    net="Neto gravado",
    pay="Pago por transferencia. CBU",
)
IN_ENGLISH = Labels(
    invoice="INVOICE",
    quote="QUOTE",
    notice="Test document, no legal value",
    customer="Seven Bridges Market Inc.",
    tax_id="Tax ID",
    number="No.",
    issued="Issue date",
    due="Due date",
    to="Bill to",
    customer_id="Customer tax ID",
    heads=("Qty", "Description", "Amount"),
    net="Net amount",
    pay="Pay by bank transfer. Account",
)
NOTICE, CUSTOMER = SPANISH.notice, SPANISH.customer


class Item(NamedTuple):
    quantity: int
    name: str
    price: str


class Paper(NamedTuple):
    """Todo lo que se escribe en una factura, ya con la forma en que la imprime ese proveedor."""

    title: str  # "FACTURA", o "PRESUPUESTO" en una de las trampas
    data: Reading
    items: list[Item]


@dataclass(frozen=True)
class Layout:
    supplier: Supplier
    point: str  # el punto de venta: la primera parte del número de factura
    first: int  # desde qué número factura
    taxes: tuple[tuple[str, Decimal, Decimal], ...]  # rótulo, alícuota y sobre qué parte del neto
    terms: int | None  # a cuántos días vence, o nada si no lo dice
    prices: tuple[int, int]  # entre cuánto y cuánto es el neto
    products: tuple[str, ...]
    paint: Callable[[Canvas, "Layout", Paper], None]
    write_date: Callable[[date], str]
    write_money: Callable[[Decimal], str]
    symbol: str
    write_name: Callable[[str], str] = str
    write_account: Callable[[str], str] = str
    labels: Labels = SPANISH


# Cómo escribe cada uno las fechas y los importes


def slashes(day: date) -> str:
    return f"{day:%d/%m/%Y}"


def in_words(day: date) -> str:
    return f"{day.day} de {MONTH_NAMES[day.month]} de {day.year}"


def comma_cents(value: Decimal) -> str:
    """1.234,56"""
    return f"{value:,.2f}".translate(str.maketrans(",.", ".,"))


def point_cents(value: Decimal) -> str:
    """1,234.56"""
    return f"{value:,.2f}"


def two_blocks(account: str) -> str:
    """Una CBU se suele partir en banco y cuenta."""
    return f"{account[:8]} {account[8:]}"


# Lápices


def write(page: Canvas, x: float, y: float, text: str, size=10, bold=False, color=INK) -> None:
    page.setFillColor(color)
    page.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    page.drawString(x, y, text)


def write_right(
    page: Canvas, x: float, y: float, text: str, size=10, bold=False, color=INK
) -> None:
    page.setFillColor(color)
    page.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    page.drawRightString(x, y, text)


def rule(page: Canvas, x1: float, x2: float, y: float, color=GREY) -> None:
    page.setStrokeColor(color)
    page.setLineWidth(0.6)
    page.line(x1, y, x2, y)


def finish_page(page: Canvas, width: float = WIDTH, notice: str = NOTICE) -> None:
    """Toda hoja dice que es de prueba."""
    page.setFillColor(GREY)
    page.setFont("Helvetica-Oblique", 8)
    page.drawCentredString(width / 2, 40, notice)
    page.showPage()


CUSTOMER_ID = cuit(50)


# Los cuatro diseños de práctica


def paint_table(page: Canvas, layout: Layout, paper: Paper) -> None:
    """Una tabla prolija: cada rótulo con su dato al lado y los totales abajo a la derecha."""
    accent, data, says = HexColor("#0f766e"), paper.data, layout.labels
    title = f"{paper.title} A" if says is SPANISH else paper.title  # la letra es de acá
    page.setFillColor(accent)
    page.rect(0, HEIGHT - 18, WIDTH, 18, stroke=0, fill=1)
    write(page, 50, 770, data.supplier, 17, bold=True)
    write(page, 50, 752, f"{says.tax_id}: {data.tax_id}", color=GREY)
    write_right(page, 545, 770, title, 17, bold=True, color=accent)
    write_right(page, 545, 752, f"{says.number} {data.number}", 11, bold=True)
    write_right(page, 545, 736, f"{says.issued}: {data.issued}")
    write_right(page, 545, 722, f"{says.due}: {data.due}")
    rule(page, 50, 545, 706)
    write(page, 50, 688, f"{says.to}: {says.customer}")
    write(page, 50, 674, f"{says.customer_id}: {CUSTOMER_ID}", color=GREY)
    page.setFillColor(HexColor("#e6f2f1"))
    page.rect(50, 636, 495, 20, stroke=0, fill=1)
    write(page, 58, 642, says.heads[0], 9, bold=True)
    write(page, 110, 642, says.heads[1], 9, bold=True)
    write_right(page, 537, 642, says.heads[2], 9, bold=True)
    y = 618
    for item in paper.items:
        write(page, 58, y, str(item.quantity))
        write(page, 110, y, item.name)
        write_right(page, 537, y, item.price)
        y -= 20
    rule(page, 330, 545, y)
    rows = [(says.net, data.net), *zip((tax[0] for tax in layout.taxes), data.taxes)]
    for label, value in rows:
        y -= 18
        write(page, 330, y, label)
        write_right(page, 537, y, f"{layout.symbol} {value}")
    y -= 26
    write(page, 330, y, "TOTAL", 13, bold=True)
    write_right(page, 537, y, f"{layout.symbol} {data.total}", 13, bold=True, color=accent)
    write(page, 50, 96, f"{says.pay}: {data.account}")
    finish_page(page, notice=says.notice)


def paint_columns(page: Canvas, layout: Layout, paper: Paper) -> None:
    """Dos columnas: primero se escriben todos los rótulos y después todos los datos.

    A la vista está ordenado, pero en el texto del PDF cada dato queda lejos de su rótulo.
    """
    accent, data = HexColor("#1e3a5f"), paper.data
    page.setFillColor(accent)
    page.rect(0, 0, 200, HEIGHT, stroke=0, fill=1)
    write(page, 24, 780, paper.title, 22, bold=True, color=white)
    write(page, 24, 762, "Original", 9, color=white)
    labels = ["Comprobante", "Emisión", "Vence", "CUIT", "CBU"]
    values = [data.number, data.issued, data.due, data.tax_id, data.account]
    for place, label in enumerate(labels):
        write(page, 24, 710 - 44 * place, label, 9, color=HexColor("#b8c7da"))
    for place, value in enumerate(values):
        write(page, 24, 696 - 44 * place, value, 11, bold=True, color=white)
    write(page, 230, 780, data.supplier, 15, bold=True, color=accent)
    write(page, 230, 762, f"Facturado a {CUSTOMER} ({CUSTOMER_ID})", 9, color=GREY)
    y = 720
    for item in paper.items:
        write(page, 230, y, f"{item.quantity} x {item.name}")
        write_right(page, 560, y, item.price)
        rule(page, 230, 560, y - 8, HexColor("#d9dee6"))
        y -= 26
    y -= 20
    names = ["Subtotal", *(tax[0] for tax in layout.taxes), "Importe total"]
    amounts = [data.net, *data.taxes, data.total]
    for place, name in enumerate(names):
        last = place == len(names) - 1
        write(page, 330, y - 20 * place, name, 12 if last else 10, bold=last)
    for place, value in enumerate(amounts):
        last = place == len(names) - 1
        text = f"{layout.symbol} {value}"
        write_right(page, 560, y - 20 * place, text, 12 if last else 10, bold=last)
    write(page, 24, 40, "Hoja 1 de 2", 9, color=white)
    finish_page(page)

    write(page, 50, 780, f"{paper.title} {data.number}", 13, bold=True, color=accent)
    write(page, 50, 764, "Hoja 2 de 2. Condiciones de venta", 9, color=GREY)
    terms = (
        "La mercadería viaja por cuenta del comprador. Los cambios se aceptan dentro de los 10 días "
        "de recibida, con el embalaje original. El pago fuera de término genera un interés del 3 % "
        "mensual. Por consultas, comunicarse con administración de lunes a viernes de 9 a 17."
    )
    for place, line in enumerate(textwrap.wrap(terms, 92)):
        write(page, 50, 730 - 16 * place, line)
    finish_page(page)


def paint_letter(page: Canvas, layout: Layout, paper: Paper) -> None:
    """Una carta: los importes están adentro de una frase."""
    data, symbol = (
        paper.data,
        f"{layout.symbol}\u00a0",
    )  # que el "$" no quede solo al final del renglón
    name = paper.title.lower()
    article, ending = ("la", "a") if name == "factura" else ("el", "o")
    write(page, 80, 770, data.supplier, 15, bold=True, color=HexColor("#7c2d12"))
    rule(page, 80, 515, 758, HexColor("#7c2d12"))
    write_right(page, 515, 722, f"Buenos Aires, {data.issued}")
    write(page, 80, 688, f"Señores de {CUSTOMER}:")
    services = " y ".join(item.name.lower() for item in paper.items[:2])
    body = [
        f"Les enviamos {article} {name} N° {data.number}, emitid{ending} por {services}.",
        (
            f"Nuestros honorarios netos son de {symbol}{data.net}. Se suma el {layout.taxes[0][0]}, "
            f"que es de {symbol}{data.taxes[0]}, así que el total a pagar es de {symbol}{data.total}."
        ),
        (
            f"Pueden hacer la transferencia a la cuenta de siempre, CBU {data.account}, y mandarnos el "
            "comprobante por este mismo medio."
        ),
        "Gracias por la confianza. Los saludamos atentamente,",
    ]
    y = 652
    for paragraph in body:
        for line in textwrap.wrap(paragraph, 80, break_on_hyphens=False):
            write(page, 80, y, line, 11)
            y -= 17
        y -= 11
    write(page, 80, y - 24, data.supplier, 11, bold=True)
    write(page, 80, y - 40, f"C.U.I.T. {data.tax_id}", 10, color=GREY)
    finish_page(page)


def paint_dollars(page: Canvas, layout: Layout, paper: Paper) -> None:
    """Una factura moderna en dólares, con el total arriba y los importes a la inglesa."""
    accent, data = HexColor("#6d28d9"), paper.data
    write(page, 56, 776, data.supplier, 12, bold=True)
    write(page, 56, 761, f"CUIT {data.tax_id}", 9, color=GREY)
    write(page, 56, 706, f"{paper.title.capitalize()} {data.number}", 24, bold=True, color=accent)
    write(page, 56, 672, f"Total: {layout.symbol} {data.total}", 14)
    write(page, 56, 654, f"Emitida el {data.issued}, vence el {data.due}", 10, color=GREY)
    write(page, 56, 614, f"Para: {CUSTOMER}, CUIT {CUSTOMER_ID}")
    y = 574
    for item in paper.items:
        write(page, 56, y, item.name)
        write(page, 330, y, f"{item.quantity} u.")
        write_right(page, 539, y, item.price)
        rule(page, 56, 539, y - 9, HexColor("#e5e0f3"))
        y -= 28
    write_right(page, 440, y, "Neto")
    write_right(page, 539, y, data.net)
    for (label, *_), value in zip(layout.taxes, data.taxes):
        y -= 18
        write_right(page, 440, y, label)
        write_right(page, 539, y, value)
    write(page, 56, 110, "Datos para el pago", 9, bold=True, color=accent)
    write(page, 56, 96, f"Cuenta en dólares, CBU {data.account}", 9)
    finish_page(page)


ALL = Decimal(1)
VAT = Decimal("0.21")
HALF_VAT = Decimal("0.105")

PRACTICE = {
    "table": Layout(
        supplier=Supplier("Papelera Tres Faroles S.R.L.", cuit(1), "ARS", cbu(1)),
        point="0003",
        first=1200,
        taxes=(("IVA 21%", VAT, ALL),),
        terms=30,
        prices=(40_000, 900_000),
        products=(
            "Resma A4 75 g",
            "Caja de cartón 40x30",
            "Cinta de embalar",
            "Sobres bolsa x 100",
            "Etiquetas térmicas",
            "Papel kraft por rollo",
        ),
        paint=paint_table,
        write_date=slashes,
        write_money=comma_cents,
        symbol="$",
    ),
    "columns": Layout(
        supplier=Supplier("Ferretería El Quetzal Azul S.A.", cuit(2), "ARS", cbu(2)),
        point="0012",
        first=48_300,
        taxes=(
            ("IVA 21%", VAT, Decimal("0.7")),
            ("IVA 10,5%", HALF_VAT, Decimal("0.3")),
            ("Percepción IIBB 3%", Decimal("0.03"), ALL),
        ),
        terms=15,
        prices=(80_000, 2_500_000),
        products=(
            "Tornillos autoperforantes",
            "Disco de corte 115 mm",
            "Pintura látex 20 l",
            "Candado de bronce",
            "Manguera reforzada",
            "Juego de llaves combinadas",
        ),
        paint=paint_columns,
        write_date=slashes,
        write_money=comma_cents,
        symbol="$",
        write_name=str.upper,
    ),
    "letter": Layout(
        supplier=Supplier("Estudio Contable Luna y Tilo", cuit(3), "ARS", cbu(3)),
        point="0002",
        first=310,
        taxes=(("IVA (21%)", VAT, ALL),),
        terms=None,
        prices=(150_000, 700_000),
        products=(
            "Liquidación de sueldos",
            "Asesoramiento impositivo",
            "Armado del balance",
            "Presentación de declaraciones juradas",
        ),
        paint=paint_letter,
        write_date=in_words,
        write_money=comma_cents,
        symbol="$",
    ),
    "dollars": Layout(
        supplier=Supplier("Nimbo Austral Software S.A.", cuit(5), "USD", cbu(5)),
        point="0005",
        first=75,
        taxes=(("IVA 21%", VAT, ALL),),
        terms=10,
        prices=(300, 9_000),
        products=(
            "Licencia mensual",
            "Horas de soporte",
            "Copias de seguridad",
            "Usuarios adicionales",
            "Integración a medida",
        ),
        paint=paint_dollars,
        write_date=date.isoformat,
        write_money=point_cents,
        symbol="USD",
        write_account=two_blocks,
    ),
}

# Aparte de los de práctica y los del examen, que se cerraron con facturas en castellano.
ENGLISH = {
    "english": Layout(
        supplier=Supplier("Three Lanterns Paper Co.", cuit(20), "USD", cbu(20)),
        point="0007",
        first=2400,
        taxes=(("VAT 21%", VAT, ALL),),
        terms=30,
        prices=(400, 9_000),
        products=(
            "A4 paper, 75 gsm",
            "Cardboard box 40x30",
            "Packing tape",
            "Bubble mailers x 100",
            "Thermal labels",
            "Kraft paper roll",
        ),
        paint=paint_table,
        write_date=date.isoformat,
        write_money=point_cents,
        symbol="USD",
        labels=IN_ENGLISH,
    ),
}
