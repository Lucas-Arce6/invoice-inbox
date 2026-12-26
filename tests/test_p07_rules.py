"""El lector sin IA: etiquetas conocidas, y fechas e importes por su forma."""

import pytest

from invoices.checks import CheckConfig, Seen, Supplier
from invoices.factory import PRACTICE_LAYOUTS, SUPPLIERS, TODAY, TRAPS, make, make_trap
from invoices.report import wrong_fields
from invoices.review import review
from invoices.rules import rules_reader

KNOWN = tuple(SUPPLIERS[name] for name in PRACTICE_LAYOUTS)
READ = rules_reader(KNOWN)


@pytest.mark.parametrize("layout", PRACTICE_LAYOUTS)
def test_reads_every_practice_layout(layout):
    for one in make([layout], count=6, seed=11):
        verdict = review(one.pdf, READ, KNOWN, Seen(), TODAY, CheckConfig())
        assert wrong_fields(one.truth, verdict.reading) == []
        assert verdict.alone


@pytest.mark.parametrize("trap", [trap for trap in TRAPS if trap != "orders"])
@pytest.mark.parametrize("layout", PRACTICE_LAYOUTS)
def test_no_trap_passes_alone(trap, layout):
    case = make_trap(trap, layout, 5)
    assert not review(case.pdf, READ, KNOWN, case.seen, case.today, CheckConfig()).alone


def test_net_and_total_with_almost_the_same_name():
    """En las facturas de luz, "Importe total" es el neto y "Total importe factura", el total."""
    reading = READ(
        "Nº factura: AB123456\nImporte total    100,00 €\nIVA reducido ( 10%) 10% s/ 90,00   9,00 €\n"
        "IVA normal ( 21%) 21% s/ 10,00   2,10 €\nTOTAL   IMPORTE   FACTURA   111,10 €"
    )
    assert (reading.net, reading.taxes, reading.total) == ("100,00", ("9,00", "2,10"), "111,10")
    assert reading.currency == "€" and reading.number == "AB123456"


def test_taxes_printed_twice_count_once():
    text = "Neto 100,00\nIVA 21% 21,00\nTotal 121,00\nDetalle: IVA 21% s/ 100,00 21,00"
    assert READ(text).taxes == ("21,00",)


def test_a_sum_that_does_not_close_is_read_as_it_is():
    """Las reglas no arreglan la factura: copian lo que dice y el control la frena."""
    reading = READ("Neto 100,00\nIVA 21% 21,00\nTotal 125,00")
    assert (reading.net, reading.taxes, reading.total) == ("100,00", ("21,00",), "125,00")


def test_label_and_date_in_different_lines():
    text = "Emisión    9 x Tornillos    388.574,64\n04/12/2026\nVence    Subtotal\n19/12/2026"
    assert (READ(text).issued, READ(text).due) == ("04/12/2026", "19/12/2026")


def test_account_of_the_customer_is_not_read():
    power = Supplier("Luz del Valle S.A.", "A12345678", "EUR", None, direct_debit=True)
    text = "Luz del Valle S.A.  CIF A12345678\nIBAN: ES12 3456 7890 1234 5678 9012"
    assert rules_reader([power])(text).account is None
    assert READ(text).account is not None


def test_nothing_to_read():
    reading = READ("Hola, ¿cómo va?")
    assert not any(reading)
