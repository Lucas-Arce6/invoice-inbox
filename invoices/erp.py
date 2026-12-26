"""Lo que se carga en Dolibarr, el programa de gestión, y la revisión de lo que quedó.

n8n solo pasa lo que sale de acá: así la cuenta y las búsquedas tienen tests. Siempre es un borrador:
este proyecto no confirma ni paga nada.
"""

import re
from collections.abc import Mapping
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .checks import Supplier, compact
from .store import Final

HOME = "ARS"  # la moneda en que lleva las cuentas Dolibarr
CURRENCIES = (
    "ARS",
    "USD",
    "EUR",
)  # las que tiene cargadas: otra la guardaría como pesos, sin avisar
RATES = tuple(Decimal(rate) for rate in ("21", "10.5", "27"))  # las alícuotas de IVA de Argentina
CENT = Decimal("0.01")
NUMBER = re.compile(
    r"(?=[^0-9]*[0-9])[A-Za-z0-9][A-Za-z0-9 ./_-]{0,39}"
)  # lo que puede ser un número


def rate_of(net: Decimal, taxes: tuple[Decimal, ...]) -> Decimal | None:
    """La alícuota que da ese impuesto exacto, si hay uno solo. Si no, `None`: no se adivina."""
    if not sum(taxes):
        return Decimal(0)
    if len(taxes) == 1:
        for rate in RATES:
            if (net * rate / 100).quantize(CENT, ROUND_HALF_UP) == taxes[0]:
                return rate
    return None


def lines_for(final: Final) -> list[dict]:
    """Los renglones del borrador. Suman siempre el total del papel."""
    rate = rate_of(final.net, final.taxes)
    if rate is not None:
        parts = [("Net amount", final.net, rate)]
    else:
        parts = [("Net amount", final.net, 0)]
        parts += [(f"Tax {n}", tax, 0) for n, tax in enumerate(final.taxes, start=1) if tax]
    if missing := final.total - final.net - sum(final.taxes):
        parts.append(("Difference with the printed total", missing, 0))
    home = final.currency == HOME
    return [
        {
            "desc": label,
            "description": label,
            "qty": 1,
            "product_type": 1,
            "tva_tx": str(rate),
            "subprice": str(price) if home else "0",
            "multicurrency_subprice": "0" if home else str(price),
        }
        for label, price, rate in parts
    ]


def seconds(day: date) -> int:
    """El mediodía de ese día, en segundos: así ningún huso horario lo corre."""
    return int(datetime.combine(day, time(12), UTC).timestamp())


def entry_for(case_id: int, final: Final, supplier: Supplier) -> dict:
    """Todo lo que n8n le manda a Dolibarr por esta factura."""
    if not NUMBER.fullmatch(final.number):
        raise ValueError(f"no puede ser un número de factura: {final.number!r}")
    if final.currency not in CURRENCIES:
        raise ValueError(f"Dolibarr no tiene la moneda {final.currency!r}")
    tax_id = compact(supplier.tax_id)
    invoice = {
        "ref_supplier": final.number,
        "date": seconds(final.issued),
        "multicurrency_code": final.currency,
        "note_private": f"Loaded by invoice-inbox, case {case_id}.",
        "lines": lines_for(final),
    }
    if final.due:
        invoice["date_echeance"] = seconds(final.due)
    return {
        "supplier": {
            "search": f"(t.siren:=:'{tax_id}')",
            "create": {
                "name": supplier.name,
                "idprof1": tax_id,
                "fournisseur": "1",
                "client": "0",
                "code_fournisseur": "auto",
            },
        },
        "invoice": {"search": f"(t.ref_supplier:=:'{final.number}')", "create": invoice},
    }


def day_of(moment: object) -> date | None:
    """El día que guardó Dolibarr, que lo cuenta en segundos."""
    try:
        return datetime.fromtimestamp(int(str(moment)), UTC).date()
    except (ValueError, OverflowError, OSError):
        return None


def differences(final: Final, saved: Mapping) -> list[str]:
    """En qué no coincide lo que guardó Dolibarr con lo que se firmó.

    No mira si sigue en borrador: la única que puede confirmarla es una persona, desde Dolibarr, y en
    ese caso ya está donde tenía que estar.
    """
    wrong = []
    if saved.get("ref_supplier") != final.number:
        wrong.append("number")
    if day_of(saved.get("date")) != final.issued:
        wrong.append("issued")
    if final.due and day_of(saved.get("date_echeance")) != final.due:
        wrong.append("due")
    if (saved.get("multicurrency_code") or HOME) != final.currency:
        return [*wrong, "currency"]  # sin la moneda, comparar el total no dice nada
    field = "total_ttc" if final.currency == HOME else "multicurrency_total_ttc"
    try:
        right = Decimal(str(saved.get(field))) == final.total
    except InvalidOperation:
        right = False
    return wrong if right else [*wrong, "total"]
