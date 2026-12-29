"""El supervisor: nueve controles que deciden si una factura puede pasar sola.

El lector copia los datos y este archivo desconfía. No usa IA: hace la cuenta, busca cada dato en el
papel, mira si el proveedor existe y si la factura ya vino. Con un solo control que no pase, la
factura va a una persona. Y un control que no se puede hacer cuenta como no pasado.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from .values import (
    ENGLISH_MONTHS,
    MONTHS,
    SYMBOL,
    ValueProblem,
    amount,
    currency,
    date_of,
    number_key,
    same_text,
)

RULES = (
    "one_invoice",  # es una factura, y una sola
    "complete",  # están los datos obligatorios
    "in_the_text",  # cada dato está en el papel, tal cual: el freno a lo inventado
    "adds_up",  # neto más impuestos da el total
    "dates",  # las fechas tienen sentido
    "supplier",  # el proveedor está en la lista, con su número fiscal y su moneda
    "not_seen",  # no llegó antes
    "account",  # la cuenta bancaria es la que tenemos anotada
    "limit",  # no supera el importe que siempre firma una persona
)
OPTIONAL = ("due", "account")  # no todas las facturas los traen


class Reading(NamedTuple):
    """Lo que sacó el lector, tal como está impreso. `None` es "no lo encontré"."""

    supplier: str | None
    tax_id: str | None
    number: str | None
    issued: str | None
    due: str | None
    net: str | None
    taxes: tuple[str, ...]
    total: str | None
    currency: str | None
    account: str | None


class Supplier(NamedTuple):
    """La ficha de un proveedor. A los de débito automático no se les mira la cuenta."""

    name: str
    tax_id: str
    currency: str
    account: str | None
    direct_debit: bool = False


@dataclass(frozen=True)
class Seen:
    """Lo que ya llegó: de la huella del archivo, o de `invoice_key`, al caso anterior."""

    files: dict[str, str] = field(default_factory=dict)
    numbers: dict[tuple[str, str], str] = field(default_factory=dict)


@dataclass(frozen=True)
class CheckConfig:
    cents: int = 2  # cuánto puede diferir la suma, por los redondeos
    max_age_days: int = 365
    sign_above: Decimal | None = None  # apagado: no hay importe que obligue a firmar


class Check(NamedTuple):
    """El resultado de un control. `facts` guarda lo que hace falta para explicarlo en la pantalla."""

    rule: str
    ok: bool
    facts: dict


def compact(raw: str) -> str:
    """Solo letras y números: "30-00000001-5" y "30000000015" son el mismo, y "S.R.L." es "SRL"."""
    return re.sub(r"[^A-Z0-9]", "", same_text(raw))


def invoice_key(tax_id: str, number: str) -> tuple[str, str]:
    """Qué factura es, sin importar cómo la escribieron: con esto se reconoce una repetida."""
    return compact(tax_id), number_key(number)


def filled(value: str | None) -> bool:
    return bool(value and value.strip())


def values_of(reading: Reading) -> dict[str, list[str]]:
    """Los datos que trae la lectura, por nombre. Los impuestos pueden ser varios."""
    named = {name: [getattr(reading, name)] for name in reading._fields if name != "taxes"}
    named["taxes"] = list(reading.taxes)
    return {name: found for name, raw in named.items() if (found := [v for v in raw if filled(v)])}


# 1. Es una factura, y una sola

LOCAL_NUMBER = r"\d{4,5} ?- ?\d{8}(?![\d-])"  # la forma argentina: "0003-00001207"
NUMBER = rf"(?P<number>{LOCAL_NUMBER}|(?=[A-Z/.,-]{{0,20}}\d)[A-Z0-9][A-Z0-9/.,-]*+)"
LOOSE = re.compile(rf"(?<![\d-]){LOCAL_NUMBER}")
COLUMN = re.compile(r"\s{2,}")  # en el texto del PDF, dos columnas comparten renglón


class Words(NamedTuple):
    """Con qué palabras se reconoce una factura en un idioma."""

    invoice: re.Pattern
    other: re.Pattern  # otro papel, si lo nombra antes que a la factura
    never: (
        re.Pattern
    )  # no es una factura aunque la nombre antes: la anula, es un borrador o lo aclara
    labelled: re.Pattern  # la palabra "factura" y, enseguida, su número
    other_label: re.Pattern  # el número que viene después es de otro papel
    month: re.Pattern  # lo que sigue a un número que es un día


SPANISH_OTHER = r"\b(?:PRESUPUESTO|REMITO|NOTA DE (?:CREDITO|DEBITO)|PRO ?-?FORMA)\b"
SPANISH_NEVER = (
    r"^NOTA DE (?:CREDITO|DEBITO|ABONO)\b|\bFACTURA (?:PRO ?-?FORMA|RECTIFICATIVA|DE ABONO)\b"
    r"|\bNO (?:ES|VALID[AO] COMO) (?:UNA )?FACTURA\b"
)
SPANISH_LABEL = r"REMITO|PEDIDO|ORDEN|PRESUPUESTO|RECIBO|CREDITO|DEBITO"
SPANISH = Words(
    invoice=re.compile(r"(?<!\bSE )\bFACTURA\b"),  # "se factura a 30 días" es el verbo
    other=re.compile(SPANISH_OTHER),
    never=re.compile(SPANISH_NEVER),
    # "FACTURA A N° 0003-00001207", "N° DE FACTURA: F-99", "FACTURA 12345678". Una letra suelta, o
    # pegada a un número argentino, es el tipo de factura. Si no, es del número.
    labelled=re.compile(
        rf"\bFACTURA(?: [ABCEM](?:(?![A-Z0-9])|(?={LOCAL_NUMBER}))| ELECTRONICA| DE VENTA| SIMPLIFICADA)*"
        rf"(?P<mark> ?(?:(?:N\.?[°O]\.?|NRO\.?|NUM\.?|NUMERO|#) ?:?|:))? ?{NUMBER}"
    ),
    other_label=re.compile(rf"(?:{SPANISH_LABEL})[ A-Z]{{0,12}}[:.°# ]*$"),
    month=re.compile(rf" (?:DE )?(?:{'|'.join(MONTHS)})\b"),
)
ENGLISH = Words(  # suman las de castellano que frenan: un papel puede mezclar los dos idiomas
    invoice=re.compile(r"\bINVOICE\b(?! (?:TO|ADDRESS)\b)"),  # a quién facturarle no es un título
    other=re.compile(
        rf"{SPANISH_OTHER}|\b(?:QUOTE|QUOTATION|ESTIMATE|(?:PURCHASE|SALES) ORDER|ORDER CONFIRMATION"
        r"|ORDEN DE COMPRA|REMITTANCE ADVICE|DELIVERY NOTE|PACKING SLIP|(?:CREDIT|DEBIT) (?:NOTE|MEMO)"
        r"|RECEIPT|STATEMENT)\b"
    ),
    never=re.compile(
        rf"{SPANISH_NEVER}|^(?:CREDIT|DEBIT) (?:NOTE|MEMO)\b"
        r"|\b(?:PRO ?-?FORMA|DRAFT|CORRECTED|CANCELL?ED|VOID|CREDIT|DEBIT) INVOICE\b"
        r"|\bINVOICE \(?PRO ?-?FORMA\b|\bNOT (?:VALID AS )?(?:AN? )?(?:TAX )?INVOICE\b"
    ),
    labelled=re.compile(  # "INVOICE NO. INV-2026-42", "INVOICE # 10442", "INVOICE NUMBER: F-99"
        rf"\bINVOICE(?P<mark> ?(?:(?:NO\b\.?|N\.?°|NUM\b\.?|NUMBER|ID|#) ?:?|:))? ?{NUMBER}"
    ),
    other_label=re.compile(
        rf"(?:{SPANISH_LABEL}|ORDER|QUOTE|QUOTATION|ESTIMATE|RECEIPT|CREDIT|DEBIT|DELIVERY|SLIP)"
        r"[ A-Z]{0,12}[:.°# ]*$"
    ),
    month=re.compile(rf" (?:{'|'.join(ENGLISH_MONTHS)})\b"),
)


def in_english(flat: str) -> bool:
    """Si el papel está en inglés, aunque también esté en castellano."""
    return ENGLISH.invoice.search(flat) is not None


def words_of(flat: str) -> Words:
    """Si el papel dice "factura", valen las palabras en castellano, que son las que rindieron el
    examen. Las de inglés son solo para el que no lo dice nunca."""
    return ENGLISH if in_english(flat) and not re.search(r"\bFACTURA\b", flat) else SPANISH


def invoice_numbers(flat: str, short: bool = False) -> list[str]:
    """Los números de factura que nombra el papel, tal como están y en orden.

    Con `short` valen también los de pocas cifras y sin "N°", como "Factura F-99".
    """
    found, words = [], words_of(flat)
    for match in words.labelled.finditer(flat):
        raw = match["number"].rstrip(".,-/")
        digits = sum(letter.isdigit() for letter in raw)
        unlabelled = not match["mark"] and digits < 6 and not short
        if not digits or unlabelled or is_date_or_price(raw):
            continue
        if raw.isdigit() and words.month.match(flat, match.end()):  # "14 de diciembre"
            continue
        found.append((match.start(), raw))
    for match in LOOSE.finditer(flat):
        if not words.other_label.search(flat[max(0, match.start() - 40) : match.start()]):
            found.append((match.start(), match[0]))
    return [raw for _, raw in sorted(found)]


def is_date_or_price(raw: str) -> bool:
    """ "Vencimiento de la factura: 13/01/2027" y "total factura: 191,32" no son números de factura."""
    for understand in (date_of, amount):
        try:
            understand(raw)
        except ValueProblem:
            continue
        return understand is date_of or not raw.isdigit()
    return False


def number_keys(flat: str) -> list[str]:
    """Las facturas distintas que nombra el papel. Las de número corto cuentan si no hay otras."""
    found = invoice_numbers(flat) or invoice_numbers(flat, short=True)
    return sorted({number_key(raw) for raw in found})


def check_one_invoice(text: str, flat: str) -> Check:
    words = words_of(flat)
    invoice, other = words.invoice.search(flat), words.other.search(flat)
    pieces = (same_text(piece) for line in text.splitlines() for piece in COLUMN.split(line))
    paper = next((match[0] for piece in pieces if (match := words.never.search(piece))), None)
    if not paper and other and (not invoice or other.start() < invoice.start()):
        paper = other[0]
    if paper or not invoice:
        return Check("one_invoice", False, {"paper": paper})
    numbers = number_keys(flat)  # si no hay ninguno, no se puede saber si es una sola
    return Check("one_invoice", len(numbers) == 1, {"numbers": numbers})


# 2. Están los datos obligatorios


def check_complete(values: dict[str, list[str]]) -> Check:
    required = [name for name in Reading._fields if name not in OPTIONAL]
    missing = [name for name in required if name not in values]
    return Check("complete", not missing, {"missing": missing})


# 3. Cada dato está en el papel

# Las formas de escribir que un importe resta: "- $ 10", "(-) 10", "10-", "(10)". Lo que hay a cada lado de él.
# El mismo guion también separa palabras. Adelante no se sabe ("Honorarios - $ 10") y lo mira una persona;
# atrás resta solo si está pegado: "10 - Contado" no es un signo.
MINUS_BEFORE = re.compile(rf"(?:-|\(-\)) ?(?:{SYMBOL} ?)?$")
MINUS_AFTER = re.compile(rf"(?: ?{SYMBOL})?(?:-(?!\d)| ?\(-\))")
OPENS = re.compile(rf"\( ?(?:{SYMBOL} ?)?$")
CLOSES = re.compile(rf" ?(?:{SYMBOL} ?)?\)")


def is_negative(flat: str, start: int, end: int) -> bool:
    """Si el importe que está en ese lugar del papel lleva un signo menos que la lectura no trae."""
    before, after = flat[max(0, start - 12) : start], flat[end : end + 12]
    if MINUS_BEFORE.search(before) or MINUS_AFTER.match(after):
        return True
    return OPENS.search(before) is not None and CLOSES.match(after) is not None


def appears(value: str, flat: str, is_amount: bool = False) -> bool:
    """Si el dato está en el papel, entero: "10,00" no está en "110,00", ni "1207" en "0003-1207"."""
    pattern = r"\s*".join(re.escape(word) for word in same_text(value).split())
    first, last = value.strip()[0], value.strip()[-1]
    before = after = ""
    if first.isalnum():
        before = r"(?<![A-Z0-9])(?<!\d[.,/-])"
    if last.isalnum():
        after = r"(?![A-Z0-9])(?![.,/-]\d)"
    if value.strip() == "$":  # el de "US$" y "U$S" es otra moneda
        before, after = r"(?<![A-Z])", r"(?![A-Z])"
    places = re.finditer(before + pattern + after, flat)
    return any(not is_amount or not is_negative(flat, *place.span()) for place in places)


def check_in_the_text(values: dict[str, list[str]], flat: str) -> Check:
    amounts = ("net", "taxes", "total")
    missing = [
        name
        for name, found in values.items()
        if not all(appears(value, flat, name in amounts) for value in found)
    ]
    # El número además tiene que ser el de la factura, y no el del pedido o el del cliente.
    numbers = number_keys(flat)
    read = {number_key(raw) for raw in values.get("number", [])}
    if numbers and "number" not in missing and not read <= set(numbers):
        missing.append("number")
    return Check("in_the_text", bool(values) and not missing, {"missing": missing})


# 4. La cuenta cierra


def check_adds_up(reading: Reading, config: CheckConfig) -> Check:
    try:
        net, total = amount(reading.net or ""), amount(reading.total or "")
        taxes = sum((amount(tax) for tax in reading.taxes), Decimal(0))
    except ValueProblem:
        return Check("adds_up", False, {})
    close = abs(net + taxes - total) <= Decimal(config.cents) / 100
    facts = {"sum": str(net + taxes), "total": str(total)}
    # Con los impuestos en cero, un neto mal leído (el total) también cerraría.
    return Check("adds_up", taxes > 0 and close and total > 0, facts)


# 5. Las fechas tienen sentido


SHORT_DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-]\d{4}")


def two_ways(raw: str | None) -> bool:
    """ "03/04/2026" es 3 de abril o 4 de marzo. En inglés se usan las dos formas."""
    match = SHORT_DATE.fullmatch(same_text(raw or ""))
    return (
        bool(match) and int(match[1]) != int(match[2]) and max(int(match[1]), int(match[2])) <= 12
    )


def check_dates(reading: Reading, today: date, config: CheckConfig, flat: str) -> Check:
    if in_english(flat):
        unclear = [name for name in ("issued", "due") if two_ways(getattr(reading, name))]
        if unclear:
            return Check("dates", False, {"why": "two_ways", "dates": unclear})
    try:
        issued = date_of(reading.issued or "")
        due = date_of(reading.due) if filled(reading.due) else None
    except ValueProblem:
        return Check("dates", False, {"why": "not_a_date"})
    if issued > today:
        why = "future"
    elif (today - issued).days > config.max_age_days:
        why = "too_old"
    elif due and due < issued:
        why = "due_before_issued"
    else:
        return Check("dates", True, {})
    return Check("dates", False, {"why": why})


# 6. El proveedor es quien dice ser

FOREIGN = re.compile(r"(?<![A-Z])U\.?(?:S\.?)? ?\$|\bUSD\b|\bDOLAR(?:ES)?\b|€|\bEUR(?:OS?)?\b")


def find_supplier(reading: Reading, suppliers: Iterable[Supplier]) -> Supplier | None:
    """La ficha que tiene ese nombre y también ese número fiscal: con uno solo no alcanza."""
    name, tax_id = compact(reading.supplier or ""), compact(reading.tax_id or "")
    if not name or not tax_id:
        return None
    for supplier in suppliers:
        if compact(supplier.name) == name and compact(supplier.tax_id) == tax_id:
            return supplier
    return None


def currency_fits(raw: str | None, supplier: Supplier, flat: str) -> bool:
    """ "$" a secas vale por la moneda del proveedor, si no factura en dólares o euros ni el papel los
    nombra: ese "$" podría ser el del tipo de cambio."""
    try:
        code = currency(raw or "")
    except ValueProblem:
        return False
    if code is None:
        return supplier.currency not in ("USD", "EUR") and not FOREIGN.search(flat)
    return code == supplier.currency


def check_supplier(
    reading: Reading, supplier: Supplier | None, suppliers: Iterable[Supplier], flat: str
) -> Check:
    if supplier:
        ok = currency_fits(reading.currency, supplier, flat)
        return Check("supplier", ok, {} if ok else {"why": "currency"})
    name, tax_id = compact(reading.supplier or ""), compact(reading.tax_id or "")
    known = any(compact(s.name) == name or compact(s.tax_id) == tax_id for s in suppliers)
    return Check("supplier", False, {"why": "mismatch" if known else "unknown"})


# 7. No llegó antes


def check_not_seen(reading: Reading, seen: Seen, sha: str) -> Check:
    if sha in seen.files:
        return Check("not_seen", False, {"case": seen.files[sha]})
    if not filled(reading.tax_id) or not filled(reading.number):
        return Check("not_seen", False, {})
    case = seen.numbers.get(invoice_key(reading.tax_id, reading.number))
    return Check("not_seen", case is None, {"case": case} if case else {})


# 8. La cuenta bancaria es la de siempre

ACCOUNTS = (
    re.compile(r"(?<![A-Z0-9])((?:\d[ -]?){21}\d)(?!\d)"),  # CBU y CVU: 22 cifras
    # IBAN: país, dos cifras, un grupo que puede llevar letras y el resto, cifras.
    re.compile(r"\b([A-Z]{2}\d{2} ?[A-Z0-9]{4}(?: ?\d{4}){2,6}(?: ?\d{1,4})?)\b"),
    re.compile(r"\bALIAS(?: CBU| CVU)? ?:? ?([A-Z0-9][A-Z0-9.-]{5,19})"),
)

ODD_ACCOUNTS = (  # las mismas, escritas de formas menos comunes
    re.compile(r"\b(?:CBU|CVU)[ :]*((?:\d[ .-]{0,3}){21}\d)(?!\d)"),
    re.compile(r"\bALIAS(?: [A-Z]+){1,3} ?: ?([A-Z0-9][A-Z0-9.-]{5,19})"),
)
NAMES_ACCOUNT = re.compile(r"\b(?:CBU|CVU|IBAN|ALIAS)(?![A-Z])")
# En inglés la cuenta no tiene una forma fija: es el número que sigue a la palabra. La del cliente, no.
ACCOUNT_WORD = r"(?<!CUSTOMER )\b(?:ACCOUNT|ACCT|A/C)\b\.?"
ENGLISH_ACCOUNT = re.compile(
    rf"{ACCOUNT_WORD}(?: (?:NUMBER|NUM|NO)\b\.?)? ?#? ?:? ?(\d[\d-]{{4,33}})"
)
NAMES_ENGLISH_ACCOUNT = re.compile(rf"{ACCOUNT_WORD}|\b(?:ROUTING|SORT CODE|SWIFT|BIC)\b")


def printed_accounts(flat: str) -> list[str]:
    """Todo lo que en el papel tiene forma de cuenta bancaria, lo haya visto el lector o no."""
    return [match[1] for shape in ACCOUNTS for match in shape.finditer(flat)]


def check_account(reading: Reading, supplier: Supplier | None, flat: str) -> Check:
    if not supplier:
        return Check("account", False, {})
    if supplier.direct_debit:  # la cuenta impresa es la del cliente
        return Check("account", True, {})
    found = printed_accounts(flat) + ([reading.account] if filled(reading.account) else [])
    found += [match[1] for shape in ODD_ACCOUNTS for match in shape.finditer(flat)]
    known = compact(supplier.account or "")
    named = NAMES_ACCOUNT.search(flat)
    if in_english(flat):
        named = named or NAMES_ENGLISH_ACCOUNT.search(flat)
        # Un pedazo de la de siempre no es otra: a veces se escribe con espacios.
        others = (match[1] for match in ENGLISH_ACCOUNT.finditer(flat))
        found += [account for account in others if compact(account) not in known]
    strange = sorted({account for account in found if compact(account) != known})
    if strange:
        return Check("account", False, {"strange": strange, "on_file": supplier.account})
    # Si el papel habla de una cuenta, la de siempre tiene que estar.
    lost = not found and named is not None
    return Check("account", not lost, {"why": "cannot_read_it"} if lost else {})


# 9. Los importes grandes los firma una persona


def check_limit(reading: Reading, config: CheckConfig) -> Check:
    if config.sign_above is None:
        return Check("limit", True, {})
    try:
        ok = amount(reading.total or "") <= config.sign_above
    except ValueProblem:
        ok = False
    return Check("limit", ok, {"sign_above": str(config.sign_above)})


def run_checks(
    text: str,
    reading: Reading,
    suppliers: Sequence[Supplier],
    seen: Seen,
    sha: str,
    today: date,
    config: CheckConfig,
) -> list[Check]:
    """Los nueve controles, siempre todos y en el orden de `RULES`: la persona ve la lista entera."""
    flat = same_text(text)
    values = values_of(reading)
    supplier = find_supplier(reading, suppliers)
    return [
        check_one_invoice(text, flat),
        check_complete(values),
        check_in_the_text(values, flat),
        check_adds_up(reading, config),
        check_dates(reading, today, config, flat),
        check_supplier(reading, supplier, suppliers, flat),
        check_not_seen(reading, seen, sha),
        check_account(reading, supplier, flat),
        check_limit(reading, config),
    ]
