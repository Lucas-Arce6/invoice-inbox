"""Pasar a valores lo que una factura trae impreso: "1.234,56" es un número y "9 de febrero", un día.

El lector (las reglas a mano o el modelo) copia los datos tal como están; entenderlos es trabajo de
este archivo. Ante la duda no adivina: tira `ValueProblem` y la factura va a una persona.
"""

import re
import unicodedata
from datetime import date
from decimal import Decimal


class ValueProblem(ValueError):
    """Eso no se entiende como el dato que se esperaba."""


# Apóstrofos y guiones que se ven casi iguales. Van antes de NFKC, que parte el "´" en dos.
LOOKALIKES = str.maketrans(dict.fromkeys("’‘´`ʼ′", "'") | dict.fromkeys("‐‑‒–—−", "-"))

CURRENCIES = {  # como la escribe la gente (ya pasada por `same_text`) -> código ISO
    "€": "EUR",
    "EUR": "EUR",
    "EURO": "EUR",
    "EUROS": "EUR",
    "US$": "USD",
    "U$S": "USD",
    "U$D": "USD",
    "USD": "USD",
    "DOLARES": "USD",
    "DOLARES ESTADOUNIDENSES": "USD",
    "ARS": "ARS",
    "PESOS ARGENTINOS": "ARS",
    "$": None,  # puede ser de varios países: lo decide la ficha del proveedor
    "PESOS": None,
}

MONTHS = {
    name: number
    for number, names in enumerate(
        [
            "ENERO",
            "FEBRERO",
            "MARZO",
            "ABRIL",
            "MAYO",
            "JUNIO",
            "JULIO",
            "AGOSTO",
            "SEPTIEMBRE SETIEMBRE",
            "OCTUBRE",
            "NOVIEMBRE",
            "DICIEMBRE",
        ],
        start=1,
    )
    for name in names.split()
}

ENGLISH_MONTHS = {  # enteros y como se abrevian: "DECEMBER" y "DEC"
    form: number
    for number, name in enumerate(
        [
            "JANUARY",
            "FEBRUARY",
            "MARCH",
            "APRIL",
            "MAY",
            "JUNE",
            "JULY",
            "AUGUST",
            "SEPTEMBER",
            "OCTOBER",
            "NOVEMBER",
            "DECEMBER",
        ],
        start=1,
    )
    for form in (name, name[:3])
}

SYMBOL = r"(?:US\$|U\$S|U\$D|USD|EUROS?|EUR|ARS|\$|€)"
AMOUNT = re.compile(rf"(-?)\s*{SYMBOL}?\s*(-?)\s*([\d.,]+)\s*{SYMBOL}?")
DECIMAL = re.compile(r"(\d+)[.,](\d{1,2})")  # un solo separador y 1 o 2 cifras: son centavos
THOUSANDS = re.compile(r"[1-9]\d{0,2}(?:([.,])\d{3})(?:\1\d{3})*")  # "1.234" son mil y pico
BOTH = re.compile(r"([1-9]\d{0,2}(?:([.,])\d{3})(?:\2\d{3})*)(?!\2)[.,](\d{1,2})")

NUMERIC_DATE = re.compile(r"(\d{1,2})([/.-])(\d{1,2})\2(\d{4})")
ISO_DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
WRITTEN_DATE = re.compile(r"(\d{1,2})(?: DE |-| )([A-Z]+)(?: DE | DEL |-| )(\d{4})")

MONTH_FIRST = re.compile(r"([A-Z]+)\.? (\d{1,2}),? (\d{4})")  # "December 14, 2026"


def same_text(raw: str) -> str:
    """El texto en una forma única: sin acentos, en mayúsculas y con los espacios juntos.

    Dos textos que una persona leería igual quedan iguales, aunque el PDF los guarde distinto.
    """
    text = unicodedata.normalize("NFKC", raw.translate(LOOKALIKES))
    text = unicodedata.normalize("NFD", text)
    text = "".join(letter for letter in text if not unicodedata.combining(letter))
    return " ".join(text.upper().split())


def amount(raw: str) -> Decimal:
    """Un importe, exacto. Si trae los dos separadores, el último es el de los centavos."""
    match = AMOUNT.fullmatch(same_text(raw))
    if not match or (match[1] and match[2]):
        raise ValueProblem(f"no es un importe: {raw!r}")
    digits = match[3]
    if digits.isdigit():
        plain = digits
    elif parts := DECIMAL.fullmatch(digits):
        plain = f"{parts[1]}.{parts[2]}"
    elif THOUSANDS.fullmatch(digits):
        plain = re.sub(r"\D", "", digits)
    elif parts := BOTH.fullmatch(digits):
        plain = re.sub(r"\D", "", parts[1]) + "." + parts[3]
    else:
        raise ValueProblem(f"no se sabe qué importe es: {raw!r}")
    return Decimal(f"{match[1] or match[2]}{plain}")


def date_of(raw: str) -> date:
    """Una fecha. El día va siempre primero, salvo que empiece por el año."""
    text, months = same_text(raw), MONTHS | ENGLISH_MONTHS
    if match := ISO_DATE.fullmatch(text):
        year, month, day = (int(part) for part in match.groups())
    elif match := NUMERIC_DATE.fullmatch(text):
        day, month, year = int(match[1]), int(match[3]), int(match[4])
    elif (match := WRITTEN_DATE.fullmatch(text)) and match[2] in months:
        day, month, year = int(match[1]), months[match[2]], int(match[3])
    elif (match := MONTH_FIRST.fullmatch(text)) and match[1] in ENGLISH_MONTHS:
        day, month, year = int(match[2]), months[match[1]], int(match[3])
    else:
        raise ValueProblem(f"no es una fecha: {raw!r}")
    try:
        return date(year, month, day)
    except ValueError:
        raise ValueProblem(f"esa fecha no existe: {raw!r}") from None


def currency(raw: str) -> str | None:
    """El código de la moneda, o `None` si es "$" a secas, que puede ser de varios países."""
    text = same_text(raw)
    if text not in CURRENCIES:
        raise ValueProblem(f"no es una moneda conocida: {raw!r}")
    return CURRENCIES[text]


def number_key(raw: str) -> str:
    """El número de factura sin lo que cambia según quién lo escriba: "0003-00001207" es "3-1207"."""
    groups = re.findall(r"[A-Z]+|[0-9]+", same_text(raw))
    return "-".join(group.lstrip("0") or "0" for group in groups)
