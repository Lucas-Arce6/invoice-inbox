"""Los nueve controles: una factura buena los pasa todos, y cada cosa rara la frena en el suyo."""

import time
from datetime import date, timedelta
from decimal import Decimal

import pytest

from invoices.checks import (
    RULES,
    CheckConfig,
    Reading,
    Seen,
    Supplier,
    invoice_key,
    invoice_numbers,
    run_checks,
)

ACCOUNT = "0000000100000000001236"
SUPPLIER = Supplier("Papelera del Sur S.R.L.", "30-00000001-5", "ARS", ACCOUNT)
OTHER = Supplier("Limpieza Norte S.A.", "30-00000002-3", "ARS", "0000000200000000004561")
DOLLARS = Supplier("Andes Software LLC", "30-00000003-1", "USD", None)
TODAY = date(2026, 12, 20)
NOTHING = Seen()  # todavía no llegó ninguna
USUAL = CheckConfig()
TEXT = f"""Papelera del Sur S.R.L.
CUIT: 30-00000001-5
FACTURA A N° 0003-00001207
Fecha de emisión: 14/12/2026    Vencimiento: 13/01/2027
Neto gravado $ 100.000,00
IVA 21% $ 21.000,00
Total $ 121.000,00
CBU {ACCOUNT}
"""
GOOD = Reading(
    supplier="Papelera del Sur S.R.L.",
    tax_id="30-00000001-5",
    number="0003-00001207",
    issued="14/12/2026",
    due="13/01/2027",
    net="100.000,00",
    taxes=("21.000,00",),
    total="121.000,00",
    currency="$",
    account=ACCOUNT,
)


def stopped(text=TEXT, reading=GOOD, seen=NOTHING, sha="nueva", today=TODAY, config=USUAL):
    """Los controles que no pasó."""
    checks = run_checks(text, reading, [SUPPLIER, OTHER, DOLLARS], seen, sha, today, config)
    return [check.rule for check in checks if not check.ok]


def swap(old: str, new: str, **fields) -> dict:
    """La factura buena con un dato cambiado, en el papel y en la lectura."""
    assert old in TEXT
    return {"text": TEXT.replace(old, new), "reading": GOOD._replace(**fields)}


def test_good_invoice_passes_alone():
    assert stopped() == []


def test_there_are_always_nine_checks():
    empty = Reading(None, None, None, None, None, None, (), None, None, None)
    for reading in (GOOD, empty):
        checks = run_checks(TEXT, reading, [SUPPLIER], NOTHING, "x", TODAY, USUAL)
        assert tuple(check.rule for check in checks) == RULES and len(RULES) == 9


def test_a_check_without_data_does_not_pass():
    """Con una lectura vacía solo pasan los que no la necesitan: uno mira el papel y otro está apagado."""
    empty = Reading(None, None, None, None, None, None, (), None, None, None)
    assert set(RULES) - set(stopped(reading=empty)) == {"one_invoice", "limit"}


# 1. Es una factura, y una sola


@pytest.mark.parametrize("paper", ["PRESUPUESTO", "Remito", "NOTA DE CRÉDITO", "Nota de\ncredito"])
def test_another_paper_stops(paper):
    assert stopped(text=TEXT.replace("FACTURA A", paper)) == ["one_invoice"]


def test_credit_note_that_names_its_invoice_stops():
    text = "Comprobante asociado: factura 0003-00001207\nNOTA DE CRÉDITO A\n" + TEXT
    assert stopped(text=text) == ["one_invoice"]


@pytest.mark.parametrize(
    "line",
    [
        "Este importe reemplaza al presupuesto enviado.",
        "Remito: 0001-00000077",
        "Remito N° 0001-00000077",
        "FACTURA A N° 0003-00001207 - Hoja 2 de 2",
        "Factura N° 3-1207",
        "Vencimiento de esta factura: 13/01/2027",
        "Fecha de emisión de la factura: 14 de diciembre de 2026",
        "Total de la factura: 121.000,00",
    ],
)
def test_ordinary_lines_do_not_stop(line):
    assert stopped(text=f"{TEXT}{line}\n") == []


@pytest.mark.parametrize(
    "second",
    ["FACTURA A N° 0003-00001208", "Factura Nro. 1208", "0003-00001208", "N° de factura: F-99"],
)
def test_two_invoices_stop(second):
    assert stopped(text=f"{TEXT}{second}\n") == ["one_invoice"]


def test_a_label_right_after_another_one_is_read():
    """ "Datos de la factura" y, abajo, "Nº factura: F-99": la primera no tapa a la segunda."""
    assert stopped(text=f"{TEXT}Datos de la factura\nNº factura: F-99\n") == ["one_invoice"]


@pytest.mark.parametrize(
    "title",
    [
        "NOTA DE CRÉDITO A N° 0003-00000015",
        "Factura rectificativa",
        "FACTURA DE ABONO",
        "Documento no válido como factura",
    ],
)
def test_another_paper_in_the_other_column_stops(title):
    """En el texto del PDF, dos columnas comparten renglón: el título no está al principio."""
    text = f"Comprobante asociado: factura 0003-00001207\nPapelera del Sur S.R.L.      {title}\n"
    assert stopped(text=text + TEXT) == ["one_invoice"]


def test_a_quote_that_talks_about_invoicing_stops():
    text = "Se factura a 30 días.\n" + TEXT.replace("FACTURA A", "PRESUPUESTO")
    assert "one_invoice" in stopped(text=text)


def test_short_numbers_without_a_label_are_counted_too():
    one = TEXT.replace("FACTURA A N° 0003-00001207", "Factura F-99")
    reading = GOOD._replace(number="F-99")
    assert stopped(text=one, reading=reading) == []
    assert stopped(text=f"{one}Factura F-100\n", reading=reading) == ["one_invoice"]


def test_a_paper_without_any_invoice_number_stops():
    """No se puede saber si es una sola: un control que no se puede hacer no pasa."""
    text = TEXT.replace("FACTURA A N° 0003-00001207", "FACTURA\nReferencia 4471")
    assert stopped(text=text, reading=GOOD._replace(number="4471")) == ["one_invoice"]


def test_a_paper_that_never_says_invoice_stops():
    assert stopped(text=TEXT.replace("FACTURA A", "")) == ["one_invoice"]


def test_a_proforma_is_not_an_invoice():
    assert stopped(text=TEXT.replace("FACTURA A", "FACTURA PROFORMA")) == ["one_invoice"]


# 2. Están los datos obligatorios


@pytest.mark.parametrize(
    "field", ["supplier", "tax_id", "number", "issued", "net", "taxes", "total", "currency"]
)
@pytest.mark.parametrize("empty", [None, "  "])
def test_missing_data_stops(field, empty):
    value = ((empty,) if empty else ()) if field == "taxes" else empty
    assert "complete" in stopped(reading=GOOD._replace(**{field: value}))


def test_due_date_and_account_are_optional():
    text = TEXT.replace("Vencimiento: 13/01/2027", "").replace(f"CBU {ACCOUNT}", "")
    assert stopped(text=text, reading=GOOD._replace(due=None, account=None)) == []


# 3. Cada dato aparece en el papel


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("supplier", "Papelera del Sud S.R.L."),
        ("number", "0003-00001270"),
        ("issued", "15/12/2026"),
        ("due", "14/01/2027"),
        ("total", "121.000,01"),
        ("taxes", ("21.000,00", "0,01")),
        ("account", "0000000100000000001237"),
        ("currency", "ARS"),
    ],
)
def test_invented_value_stops(field, value):
    assert "in_the_text" in stopped(reading=GOOD._replace(**{field: value}))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("net", "0.000,00"),
        ("net", "00.000,00"),
        ("total", "121.000"),
        ("total", "21.000,0"),
        ("number", "00001207"),
        ("number", "0003"),
        ("tax_id", "30-00000001"),
        ("supplier", "Papelera del Su"),
    ],
)
def test_part_of_a_bigger_number_does_not_count(field, value):
    assert "in_the_text" in stopped(reading=GOOD._replace(**{field: value}))


@pytest.mark.parametrize(
    "printed",
    [
        "$ -121.000,00",
        "-$ 121.000,00",
        "- 121.000,00",
        "$ - 121.000,00",
        "- $ 121.000,00",
        "−121.000,00",  # el signo menos de verdad, que no es el guion
        "$ 121.000,00-",
        "121.000,00 $-",
        "(121.000,00)",
        "($ 121.000,00)",
        "$ (121.000,00)",
        "( 121.000,00 )",
        "(-) $ 121.000,00",
        "$ (-) 121.000,00",
        "$ 121.000,00 (-)",
        "121.000,00 $ (-)",
        "(-) EUROS 121.000,00",
    ],
)
@pytest.mark.parametrize("read", ["121.000,00", "$ 121.000,00"])
def test_a_lost_minus_sign_is_noticed(printed, read):
    text = TEXT.replace("$ 121.000,00", printed)
    assert "in_the_text" in stopped(text=text, reading=GOOD._replace(total=read))


@pytest.mark.parametrize(
    "printed",
    [
        "(IVA incluido) $ 121.000,00",
        "$ 121.000,00 (pesos)",
        "(en pesos: $ 121.000,00)",
        "$ 121.000,00 - Contado",
        "$ 121.000,00 $ - Pagado",
        "$ 121.000,00 (- 30 días)",
        "a 30 días- Total $ 121.000,00",
    ],
)
def test_a_dash_or_a_bracket_that_is_not_a_sign_is_fine(printed):
    assert stopped(text=TEXT.replace("$ 121.000,00", printed)) == []


def test_the_same_amount_without_the_minus_somewhere_else_counts():
    assert stopped(text=TEXT + "Saldo anterior: (121.000,00)") == []


def test_text_broken_in_two_lines_is_found():
    text = TEXT.replace("Papelera del Sur S.R.L.", "PAPELERA\n   DEL SUR S.R.L.")
    assert stopped(text=text) == []


def test_a_peso_sign_inside_a_dollar_sign_is_not_a_peso_sign():
    assert "in_the_text" in stopped(text=TEXT.replace("$", "US$"))
    assert "in_the_text" in stopped(text=TEXT.replace("$", "U$S"))


@pytest.mark.parametrize("line", ["Pedido 4471", "Cliente N° 4471", "Remito: 0001-00004471"])
def test_the_number_of_something_else_stops(line):
    """Está en el papel, pero no es el de la factura: con ese número, una repetida entraría de nuevo."""
    reading = GOOD._replace(number=line.split()[-1])
    assert stopped(text=f"{TEXT}{line}\n", reading=reading) == ["in_the_text"]


# 4. La cuenta cierra


@pytest.mark.parametrize(("total", "ok"), [("121.000,02", True), ("121.000,03", False)])
def test_sum_off_by_more_than_two_cents_stops(total, ok):
    assert stopped(**swap("121.000,00", total, total=total)) == ([] if ok else ["adds_up"])


def test_two_taxes_are_added():
    text = TEXT.replace("Total $ 121.000,00", "Percepción IIBB $ 3.000,00\nTotal $ 124.000,00")
    reading = GOOD._replace(taxes=("21.000,00", "3.000,00"), total="124.000,00")
    assert stopped(text=text, reading=reading) == []
    assert stopped(text=text, reading=reading._replace(taxes=("21.000,00",))) == ["adds_up"]


def test_a_net_that_is_already_the_total_stops():
    """El papel imprime un impuesto en cero y el lector no vio los otros: la cuenta cierra igual."""
    text = f"{TEXT}IVA 27% $ 0,00\n"
    reading = GOOD._replace(net="121.000,00", taxes=("0,00",))
    assert stopped(text=text, reading=reading) == ["adds_up"]


def test_an_amount_nobody_understands_stops():
    assert "adds_up" in stopped(**swap("121.000,00", "121.00.0", total="121.00.0"))


def test_a_total_that_is_not_positive_stops():
    text = "FACTURA N° 0003-00001207\nneto -100,00 iva -21,00 total -121,00"
    reading = GOOD._replace(net="-100,00", taxes=("-21,00",), total="-121,00")
    assert "adds_up" in stopped(text=text, reading=reading)


# 5. Las fechas tienen sentido


@pytest.mark.parametrize(
    ("issued", "ok"),
    [
        (TODAY, True),
        (TODAY + timedelta(days=1), False),
        (TODAY - timedelta(days=365), True),
        (TODAY - timedelta(days=366), False),
    ],
)
def test_issue_date_must_make_sense(issued, ok):
    raw = f"{issued:%d/%m/%Y}"
    assert stopped(**swap("14/12/2026", raw, issued=raw)) == ([] if ok else ["dates"])


def test_due_before_issued_stops():
    assert stopped(**swap("13/01/2027", "13/12/2026", due="13/12/2026")) == ["dates"]
    assert stopped(**swap("13/01/2027", "14/12/2026", due="14/12/2026")) == []


def test_impossible_due_date_stops():
    assert stopped(**swap("13/01/2027", "31/02/2027", due="31/02/2027")) == ["dates"]


# 6. El proveedor es quien dice ser


def test_unknown_supplier_stops():
    changed = TEXT.replace("Papelera del Sur S.R.L.", "Papelera Nueva S.A.")
    changed = changed.replace("30-00000001-5", "30-00000009-0")
    reading = GOOD._replace(supplier="Papelera Nueva S.A.", tax_id="30-00000009-0")
    assert "supplier" in stopped(text=changed, reading=reading)


def test_tax_id_of_someone_else_stops():
    assert "supplier" in stopped(**swap("30-00000001-5", OTHER.tax_id, tax_id=OTHER.tax_id))


def test_name_of_someone_else_stops():
    assert "supplier" in stopped(**swap(SUPPLIER.name, OTHER.name, supplier=OTHER.name))


def test_punctuation_does_not_make_another_supplier():
    text = TEXT.replace("S.R.L.", "SRL").replace("30-00000001-5", "30000000015")
    reading = GOOD._replace(supplier="Papelera del Sur SRL", tax_id="30000000015")
    assert stopped(text=text, reading=reading) == []


@pytest.mark.parametrize(
    ("symbol", "ok"), [("$", True), ("ARS", True), ("US$", False), ("€", False), ("kWh", False)]
)
def test_currency_must_be_the_one_of_the_supplier(symbol, ok):
    result = stopped(text=TEXT.replace("$", symbol), reading=GOOD._replace(currency=symbol))
    assert result == ([] if ok else ["supplier"])


def test_a_bare_peso_sign_is_not_enough_for_a_supplier_in_dollars():
    text = TEXT.replace(SUPPLIER.name, DOLLARS.name).replace(SUPPLIER.tax_id, DOLLARS.tax_id)
    text = text.replace(f"CBU {ACCOUNT}", "")
    reading = GOOD._replace(supplier=DOLLARS.name, tax_id=DOLLARS.tax_id, account=None)
    assert stopped(text=text, reading=reading) == ["supplier"]
    in_dollars = text.replace("$", "US$")
    assert stopped(text=in_dollars, reading=reading._replace(currency="US$")) == []


def test_a_bare_peso_sign_next_to_dollars_stops():
    """El total en dólares y el tipo de cambio en pesos: el lector copió el "$" del renglón que no era."""
    text = TEXT.replace("$ ", "US$ ") + "Tipo de cambio: $ 1.450,00\n"
    assert stopped(text=text) == ["supplier"]


@pytest.mark.parametrize("symbol", ["US $", "U$$", "U$", "U.S.$", "U$S", "us$"])
def test_dollars_written_in_any_way_are_not_pesos(symbol):
    assert stopped(text=TEXT.replace("$", symbol)) in (["supplier"], ["in_the_text", "supplier"])


# 7. No llegó antes


def test_same_file_stops():
    assert stopped(seen=Seen(files={"nueva": "caso-1"})) == ["not_seen"]


@pytest.mark.parametrize("before", ["0003-00001207", "3-1207", "0003 00001207"])
@pytest.mark.parametrize("tax_id", ["30-00000001-5", "30000000015"])
def test_same_number_written_differently_is_a_repeat(before, tax_id):
    seen = Seen(numbers={invoice_key(tax_id, before): "caso-1"})
    assert stopped(seen=seen) == ["not_seen"]


def test_same_number_from_another_supplier_is_fine():
    assert stopped(seen=Seen(numbers={invoice_key(OTHER.tax_id, "0003-00001207"): "caso-1"})) == []


def test_the_first_case_is_named():
    seen = Seen(numbers={invoice_key(SUPPLIER.tax_id, "3-1207"): "caso-1"})
    checks = run_checks(TEXT, GOOD, [SUPPLIER], seen, "x", TODAY, USUAL)
    assert next(c for c in checks if c.rule == "not_seen").facts == {"case": "caso-1"}


# 8. La cuenta bancaria es la de siempre


def test_changed_account_stops():
    new = "0000000900000000009991"
    assert stopped(**swap(ACCOUNT, new, account=new)) == ["account"]


@pytest.mark.parametrize(
    "printed",
    [
        "0000000900000000009991",
        "00000009 00000000009991",
        "0000000-9 0000000000999-1",
        "0000 0009 0000\n0000 0099 91",
        "ES91 2100 0418 4502 0005 1332",
        "ES9121000418450200051332",
        "NL91 ABNA 0417 1643 00",
        "Alias: cobros.papelera.sur",
        "Alias para pagos: nuevo.cobro",
        "CBU 00000009 - 00000000009991",
        "CBU00000009 00000000009991",
    ],
)
@pytest.mark.parametrize("read", [None, ACCOUNT])
def test_account_the_reader_missed_stops(printed, read):
    """Aunque el lector no la haya visto, o haya visto la de siempre al lado de una nueva."""
    text = f"{TEXT}Nueva cuenta para pagos: {printed} a nombre nuestro\n"
    assert stopped(text=text, reading=GOOD._replace(account=read)) == ["account"]


def test_known_account_written_with_spaces_is_the_same():
    spaced = "00000001 00000000001236"
    assert stopped(**swap(ACCOUNT, spaced, account=spaced)) == []


def test_an_account_that_cannot_be_read_stops():
    """El papel habla de una cuenta y la de siempre no está: algo cambió, aunque no se sepa qué."""
    text = TEXT.replace(f"CBU {ACCOUNT}", "CBU: ver sello al dorso")
    assert stopped(text=text, reading=GOOD._replace(account=None)) == ["account"]


def test_a_paper_that_names_no_account_is_fine():
    text = TEXT.replace(f"CBU {ACCOUNT}", "")
    assert stopped(text=text, reading=GOOD._replace(account=None)) == []


def test_account_of_a_supplier_without_one_on_file_stops():
    supplier = SUPPLIER._replace(account=None)
    checks = run_checks(TEXT, GOOD, [supplier], NOTHING, "x", TODAY, USUAL)
    assert [c.rule for c in checks if not c.ok] == ["account"]


def test_direct_debit_supplier_is_not_checked():
    supplier = SUPPLIER._replace(account=None, direct_debit=True)
    checks = run_checks(TEXT, GOOD, [supplier], NOTHING, "x", TODAY, USUAL)
    assert all(check.ok for check in checks)


# 9. Los importes grandes los firma una persona


def test_limit_is_off_by_default_and_stops_above_it():
    assert stopped(config=CheckConfig(sign_above=None)) == []
    assert stopped(config=CheckConfig(sign_above=Decimal(121000))) == []
    assert stopped(config=CheckConfig(sign_above=Decimal("120999.99"))) == ["limit"]


@pytest.mark.parametrize(
    "number", ["BN9408486219", "AB-1234567", "CE20260001", "A12345678", "E-2026-000123"]
)
@pytest.mark.parametrize("label", ["FACTURA ", "FACTURA N° ", "FACTURA SIMPLIFICADA "])
def test_number_that_starts_with_letters(label, number):
    """La letra del tipo de factura (A, B, C...) no se puede comer la primera del número."""
    assert invoice_numbers(label + number) == [number]


@pytest.mark.parametrize(
    "line, number",
    [
        ("FACTURA A 0003-00001207", "0003-00001207"),
        ("FACTURA A0003-00001207", "0003-00001207"),
        ("FACTURA B N° 12345678", "12345678"),
        ("FACTURA ELECTRONICA C 12345678", "12345678"),
    ],
)
def test_the_letter_of_the_invoice_type_is_not_the_number(line, number):
    assert set(invoice_numbers(line)) == {number}


@pytest.mark.parametrize("piece", ["FACTURA/", "FACTURA A ", "ES12 ABCD 1234 ", "1 ", "ALIAS CBU "])
def test_a_text_made_to_waste_time_does_not(piece):
    """Un papel de 60.000 letras armado para marear al buscador se controla igual, y rápido."""
    start = time.perf_counter()
    stopped(text=(piece * 60_000)[:60_000])
    assert time.perf_counter() - start < 2
