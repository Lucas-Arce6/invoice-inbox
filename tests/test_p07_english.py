"""Una factura en inglés pasa por los mismos nueve controles, con las palabras de su idioma."""

from datetime import date

import pytest

from invoices.checks import CheckConfig, Reading, Seen, Supplier, invoice_numbers, run_checks
from invoices.words import explained

ACCOUNT = "0000002000000000158393"
SUPPLIER = Supplier("Three Lanterns Paper Co.", "30-00000020-1", "USD", ACCOUNT)
TEXT = f"""Three Lanterns Paper Co.     INVOICE
Tax ID: 30-00000020-1     No. 0007-00002404
Issue date: 2026-12-14    Due date: 2027-01-13
Net amount USD 1,000.00
VAT 21% USD 210.00
TOTAL USD 1,210.00
Pay by bank transfer. Account: {ACCOUNT}
"""
GOOD = Reading(
    supplier="Three Lanterns Paper Co.",
    tax_id="30-00000020-1",
    number="0007-00002404",
    issued="2026-12-14",
    due="2027-01-13",
    net="1,000.00",
    taxes=("210.00",),
    total="1,210.00",
    currency="USD",
    account=ACCOUNT,
)


def checked(text=TEXT, reading=GOOD):
    """Los controles que no pasó."""
    today = date(2026, 12, 20)
    checks = run_checks(text, reading, [SUPPLIER], Seen(), "nueva", today, CheckConfig())
    return [check for check in checks if not check.ok]


def stopped(text=TEXT, reading=GOOD):
    return [check.rule for check in checked(text, reading)]


def swap(old: str, new: str, **fields) -> dict:
    """La factura buena con un dato cambiado, en el papel y en la lectura."""
    assert old in TEXT
    return {"text": TEXT.replace(old, new), "reading": GOOD._replace(**fields)}


def test_good_invoice_passes_alone():
    assert stopped() == []


@pytest.mark.parametrize(
    "title",
    [
        "QUOTE",
        "Quotation",
        "ESTIMATE",
        "PURCHASE ORDER",
        "SALES ORDER",
        "ORDER CONFIRMATION",
        "REMITTANCE ADVICE",
        "DELIVERY NOTE",
        "Packing slip",
        "RECEIPT",
        "CREDIT NOTE",
        "CREDIT MEMO",
        "CREDIT INVOICE",
        "PROFORMA INVOICE",
        "PRO-FORMA INVOICE",
        "INVOICE (PRO FORMA)",
        "DRAFT INVOICE",
        "VOID INVOICE",
        "This is not an invoice",
        "NOT A TAX INVOICE",
        "PRESUPUESTO",
        "ORDEN DE COMPRA",
        "NOTA DE CRÉDITO",
    ],
)
def test_another_paper_stops(title):
    """Aunque más abajo nombre a la factura, se sabe qué papel es."""
    (check,) = checked(TEXT.replace("INVOICE", title) + "For invoice No. 0007-00002404")
    assert check.rule == "one_invoice" and check.facts["paper"]


def test_a_paper_that_only_says_where_to_invoice_stops():
    for line in ("Invoice to: Seven Bridges Market Inc.", "Invoice address: 7 Bridge St."):
        assert "one_invoice" in stopped(TEXT.replace("INVOICE", "BOOKING") + line)


@pytest.mark.parametrize(
    "line",
    [
        "Invoice date: 2026-12-14",
        "Invoice total: 1,210.00",
        "Invoice to: Seven Bridges Market Inc.",
        "Purchase order No. 0004-00000099",
        "Please quote this number when you pay.",
        "We invoice on December 14, 2026.",
        "Your invoice 14 December 2026",
    ],
)
def test_ordinary_lines_do_not_stop(line):
    assert stopped(TEXT + line) == []


def test_two_invoices_stop():
    assert stopped(TEXT + "INVOICE No. 0007-00002405") == ["one_invoice"]


@pytest.mark.parametrize(
    ("line", "number"),
    [
        ("INVOICE NO. INV-2026-0042", "INV-2026-0042"),
        ("Invoice number: 88-1520", "88-1520"),
        ("INVOICE # 10442", "10442"),
        ("Tax invoice #A-77", "A-77"),
        ("Invoice ID: 5521", "5521"),
        ("Invoice INV-000123", "INV-000123"),
    ],
)
def test_numbers_the_english_way(line, number):
    assert invoice_numbers(line.upper()) == [number]


BOTH = "FACTURA / INVOICE"


def test_a_paper_in_both_languages_follows_the_spanish_rules():
    """Las reglas en castellano son las que se midieron: las de inglés no las tocan."""
    assert invoice_numbers(f"{BOTH} NO. INV-2026-0042") == []
    assert stopped(TEXT.replace("INVOICE", BOTH)) == []


# "03/04/2026" es 3 de abril o 4 de marzo, según de dónde sea el proveedor


@pytest.mark.parametrize(("field", "day"), [("issued", "12/11/2026"), ("due", "01/02/2027")])
def test_a_date_that_can_be_read_two_ways_stops(field, day):
    unclear = swap(getattr(GOOD, field), day, **{field: day})
    (check,) = checked(**unclear)
    said = explained(check)
    assert "two ways" in said["why"] and "dos formas" in said["why_es"]
    assert said["fields"] == [field]
    # También si el papel está en los dos idiomas.
    unclear["text"] = unclear["text"].replace("INVOICE", BOTH)
    assert stopped(**unclear) == ["dates"]


@pytest.mark.parametrize(
    "day", ["14/12/2026", "12/12/2026", "14-12-2026", "December 14, 2026", "14 Dec 2026"]
)
def test_a_date_with_only_one_reading_is_fine(day):
    assert stopped(**swap("2026-12-14", day, issued=day)) == []


def test_month_first_never_becomes_another_day():
    """12/14/2026 se entiende de una sola forma, pero este lector pone el día primero: no adivina."""
    assert stopped(**swap("2026-12-14", "12/14/2026", issued="12/14/2026")) == ["dates"]


@pytest.mark.parametrize("label", ["Account number", "Acct. no.", "Routing", "Sort code", "SWIFT"])
def test_an_account_the_reader_missed_stops(label):
    """Una cuenta de otro país no tiene una forma fija: si el papel la nombra y nadie la leyó, frena."""
    text = TEXT.replace(f"Account: {ACCOUNT}", f"{label}: 12-345678")
    assert stopped(text, GOOD._replace(account=None)) == ["account"]


@pytest.mark.parametrize(
    "line",
    [
        "New account: 987654321",
        "Pay to A/C No: 1234-5678",
        "Acct # 55443322",
        "Account number 5566778",
    ],
)
def test_a_second_account_stops(line):
    """La de siempre está y el lector la leyó, pero el papel pide pagar en otra."""
    assert stopped(TEXT + line) == ["account"]


def test_known_account_written_in_pieces_is_the_same():
    pieces = f"{ACCOUNT[:8]} {ACCOUNT[8:]}"
    assert stopped(**swap(ACCOUNT, pieces, account=pieces)) == []


def test_the_number_of_the_customer_is_not_a_bank_account():
    text = TEXT.replace(f"Account: {ACCOUNT}", "Customer account: 55213")
    assert stopped(text, GOOD._replace(account=None)) == []


def test_changed_account_stops():
    assert stopped(**swap(ACCOUNT, "US-9988776655", account="US-9988776655")) == ["account"]
