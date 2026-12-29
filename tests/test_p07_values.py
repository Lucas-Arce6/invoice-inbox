"""Entender importes, fechas y números escritos de muchas formas."""

from datetime import date
from decimal import Decimal

import pytest

from invoices.values import ValueProblem, amount, currency, date_of, number_key, same_text


@pytest.mark.parametrize(
    "raw",
    ["1.234,56", "1,234.56", "1234,56", "1234.56", "$ 1.234,56", "1.234,56 €", "US$ 1,234.56"],
)
def test_amounts(raw):
    assert amount(raw) == Decimal("1234.56")


@pytest.mark.parametrize(
    ("raw", "value"),
    [("0,20", "0.20"), ("-15,00", "-15.00"), ("- $ 15,00", "-15.00"), ("$ -15,00", "-15.00")],
)
def test_small_and_negative_amounts(raw, value):
    assert amount(raw) == Decimal(value)


def test_an_amount_is_exact():
    """Nunca pasa por coma flotante: 0,1 + 0,2 tiene que dar 0,3 justo."""
    assert amount("0,1") + amount("0,2") == Decimal("0.3")


@pytest.mark.parametrize(
    ("raw", "value"), [("1.234", 1234), ("1,234", 1234), ("12.345.678", 12345678), ("1234", 1234)]
)
def test_thousands_without_cents(raw, value):
    assert amount(raw) == value


@pytest.mark.parametrize(
    "raw",
    ["", "X,XX", "12,5,7", "1.23.4", "0,200", "3 100,00", "12.5,75", "1234,567", "$", "15 kg"],
)
def test_not_an_amount(raw):
    with pytest.raises(ValueProblem):
        amount(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "09 de febrero de 2016",
        "9 de Febrero de 2016",
        "9 de\nfebrero de 2016",
        "09/02/2016",
        "9/2/2016",
        "09.02.2016",
        "09-02-2016",
        "09-febrero-2016",
        "2016-02-09",
        "February 9, 2016",
        "Feb. 9 2016",
        "9 February 2016",
        "09-Feb-2016",
    ],
)
def test_dates(raw):
    assert date_of(raw) == date(2016, 2, 9)


def test_both_spellings_of_september():
    assert date_of("1 de setiembre de 2026") == date_of("1 de septiembre de 2026")


@pytest.mark.parametrize(
    "raw", ["31/02/2026", "02/2026", "", "09/02-2016", "9 de brumario de 2016"]
)
def test_impossible_date(raw):
    with pytest.raises(ValueProblem):
        date_of(raw)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("€", "EUR"),
        ("EUR", "EUR"),
        ("euros", "EUR"),
        ("US$", "USD"),
        ("U$S", "USD"),
        ("USD", "USD"),
        ("Dólares", "USD"),
        ("ARS", "ARS"),
        ("pesos argentinos", "ARS"),
        ("$", None),
        ("pesos", None),
    ],
)
def test_currency(raw, code):
    assert currency(raw) == code


@pytest.mark.parametrize("raw", ["", "XYZ", "kWh"])
def test_unknown_currency_is_not_the_same_as_a_bare_peso_sign(raw):
    """ "$" a secas puede ser la moneda del proveedor; algo que no se entiende, no."""
    with pytest.raises(ValueProblem):
        currency(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "Librería D'Alessio",
        "LIBRERÍA\n  D’ALESSIO",
        "Librería D´Alessio",
        "Librer\u0069\u0301a D`Alessio",  # el acento guardado como una marca aparte
        "Libreria\u00a0D'Alessio ",
    ],
)
def test_same_text_written_differently(raw):
    assert same_text(raw) == "LIBRERIA D'ALESSIO"


def test_different_names_stay_different():
    assert same_text("Papelera del Sur") != same_text("Papelera del Sud")


@pytest.mark.parametrize("raw", ["0003-00001207", "3-1207", "0003 00001207", "0003–00001207"])
def test_number_key(raw):
    assert number_key(raw) == "3-1207"


def test_number_key_keeps_different_numbers_apart():
    assert number_key("31-207") != number_key("3-1207")
    assert number_key("FE1207") == number_key("fe-01207") != number_key("1207")
    assert number_key("0-0") == "0-0"
