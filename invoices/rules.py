"""El lector sin IA: reglas escritas a mano, que es lo que un modelo tiene que superar.

Conoce a los proveedores de la lista, unas cuantas etiquetas ("Neto gravado", "Fecha de cargo") y la
forma que tienen las fechas, los importes y los números de factura. Copia lo que encuentra al lado de
cada etiqueta, sin corregir nada: si la cuenta no cierra, que la frene el control.
"""

import re
from collections.abc import Callable, Sequence

from .checks import Reading, Supplier, appears, invoice_numbers, printed_accounts
from .values import MONTHS, amount, same_text

MONEY = r"-?(?:\d{1,3}(?:[.,]\d{3})+|\d+)[.,]\d{2}(?![\d]|[.,]\d)"
DAY = re.compile(
    rf"\b(?:\d{{1,2}} DE (?:{'|'.join(MONTHS)}) DE \d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}"
    r"|\d{1,2}([/.-])\d{1,2}\1\d{4})\b"
)
TAX_ID = re.compile(r"\b(?:C\.?U\.?I\.?T|C\.?I\.?F|N\.?I\.?F)\b\.?:? ?([A-Z]?\d[\d-]{5,12}[A-Z]?)")

# Las etiquetas, de la más clara a la más dudosa. "Importe total" está en las dos listas: en las
# facturas de luz es el neto y en otras es lo que se paga.
NET = ("NETO GRAVADO", "NETOS?", "BASE IMPONIBLE", "SUBTOTAL", "IMPORTE TOTAL")
TOTAL = ("TOTAL IMPORTE FACTURA", "IMPORTE FACTURA", "TOTAL A PAGAR", "IMPORTE TOTAL", "TOTAL")
ISSUED = ("EMISION FACTURA", "FECHA DE EMISION", "EMISION", "EMITIDA EL", "FECHA DE FACTURA")
DUE = ("FECHA DE CARGO", "VENCIMIENTO", "VENCE EL", "VENCE", "VTO")
CURRENCY = re.compile(r"US\$|U\$[SD]|\bUSD\b|€|\bEUROS?\b|\$")

# "IVA 21% $ 21.000,00" o "IGIC reducido (2%) 2% s/ 91,56 1,83 €": la alícuota, a veces sobre qué
# importe se calcula ("s/") y el impuesto.
TAX = re.compile(
    r"(?<![\d.,-])(\d{1,2}(?:[.,]\d{1,2})?) ?% ?\)?(?: ?\d{1,2}(?:[.,]\d{1,2})? ?%)?"
    rf"(?: ?S/ ?{MONEY} ?€?)?[^\d-]{{0,20}}({MONEY})"
)


def after(labels: Sequence[str], flat: str) -> list[str]:
    """Los importes que siguen a esas etiquetas, en el orden de la lista."""
    found = []
    for label in labels:
        for match in re.finditer(rf"\b{label}\b[^\d-]{{0,30}}({MONEY})", flat):
            if match[1] not in found:
                found.append(match[1])
    return found


def date_after(labels: Sequence[str], flat: str) -> str | None:
    """La primera fecha que aparece poco después de una de esas etiquetas."""
    for label in labels:
        for place in re.finditer(rf"\b{label}\b", flat):
            if match := DAY.search(flat, place.end(), place.end() + 200):
                return match[0]
    return None


def read_amounts(flat: str) -> tuple[str | None, tuple[str, ...], str | None]:
    """Neto, impuestos y total. Entre etiquetas con nombres parecidos, elige las que cierran.

    Si no cierra ninguna combinación, se queda con las más claras: la factura puede estar mal, y
    decirlo es trabajo del control.
    """
    taxes = tuple(dict.fromkeys(match.groups() for match in TAX.finditer(flat)))
    taxes = tuple(tax for _, tax in taxes)
    nets, totals = after(NET, flat), after(TOTAL, flat)
    extra = sum(amount(tax) for tax in taxes)
    for total in totals:
        for net in nets:
            if amount(net) + extra == amount(total):
                return net, taxes, total
    total = totals[0] if totals else None
    net = next((value for value in nets if value != total), None)
    return net, taxes, total


def read_supplier(flat: str, suppliers: Sequence[Supplier]) -> tuple[str | None, str | None]:
    """El proveedor de la lista que está en el papel, con nombre y número fiscal.

    Si solo coincide el nombre, el número fiscal es el que diga el papel: puede ser el de otro.
    """
    named = [one for one in suppliers if appears(one.name, flat)]
    for supplier in named:
        if appears(supplier.tax_id, flat):
            return supplier.name, supplier.tax_id
    printed = TAX_ID.search(flat)
    return named[0].name if named else None, printed[1] if printed else None


def rules_reader(suppliers: Sequence[Supplier]) -> Callable[[str], Reading]:
    """Arma el lector para esa lista de proveedores."""
    direct_debit = {supplier.name for supplier in suppliers if supplier.direct_debit}

    def read(text: str) -> Reading:
        flat = same_text(text)
        name, tax_id = read_supplier(flat, suppliers)
        net, taxes, total = read_amounts(flat)
        first_day, symbol = DAY.search(flat), CURRENCY.search(flat)
        numbers = invoice_numbers(flat)
        # A los que cobran por débito, la cuenta impresa es la del cliente.
        accounts = [] if name in direct_debit else printed_accounts(flat)
        return Reading(
            supplier=name,
            tax_id=tax_id,
            number=numbers[0] if numbers else None,
            issued=date_after(ISSUED, flat) or (first_day[0] if first_day else None),
            due=date_after(DUE, flat),
            net=net,
            taxes=taxes,
            total=total,
            currency=symbol[0] if symbol else None,
            account=accounts[0] if accounts else None,
        )

    return read
