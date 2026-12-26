"""Lo que se carga en el programa de gestión tiene que dar lo mismo que el papel, centavo por centavo."""

from datetime import date
from decimal import Decimal

import pytest
from test_p07_checks import SUPPLIER

from invoices.erp import differences, entry_for
from invoices.store import Final

FINAL = Final(
    supplier_id=1,
    number="0003-00001207",
    issued=date(2026, 12, 14),
    due=date(2027, 1, 13),
    net=Decimal("100000.00"),
    taxes=(Decimal("21000.00"),),
    total=Decimal("121000.00"),
    currency="ARS",
)
SAVED = {
    "id": 9,
    "ref_supplier": "0003-00001207",
    "multicurrency_code": "ARS",
    "date": 1797206400,  # 14/12/2026
    "date_echeance": "1799798400",  # 13/1/2027
    "total_ttc": "121000.00000000",
    "multicurrency_total_ttc": "121000.00000000",
}


def lines(**changes) -> list[tuple[str, str]]:
    """Los renglones de esa factura: cuánto y con qué IVA."""
    entry = entry_for(7, FINAL._replace(**changes), SUPPLIER)
    return [(line["subprice"], line["tva_tx"]) for line in entry["invoice"]["create"]["lines"]]


def test_one_vat_line_when_the_rate_is_exact():
    assert lines() == [("100000.00", "21")]
    odd = {"net": Decimal("333.33"), "taxes": (Decimal("35.00"),), "total": Decimal("368.33")}
    assert lines(**odd) == [("333.33", "10.5")]


def test_separate_lines_otherwise():
    """Dos impuestos, o uno que no sale de ninguna alícuota: cada uno en su renglón, sin inventar."""
    two = {"taxes": (Decimal("21000.00"), Decimal("3000.00")), "total": Decimal("124000.00")}
    assert lines(**two) == [("100000.00", "0"), ("21000.00", "0"), ("3000.00", "0")]
    one = {"taxes": (Decimal("20999.99"),), "total": Decimal("120999.99")}
    assert lines(**one) == [("100000.00", "0"), ("20999.99", "0")]


def test_difference_line():
    """El borrador suma lo que dice el papel, aunque el papel no cierre: la diferencia queda a la vista."""
    assert lines(total=Decimal("112000.00")) == [("100000.00", "21"), ("-9000.00", "0")]
    assert lines(total=Decimal("121000.01")) == [("100000.00", "21"), ("0.01", "0")]


def test_without_taxes():
    assert lines(taxes=(), total=Decimal("100000.00")) == [("100000.00", "0")]


@pytest.mark.parametrize("currency", ["USD", "EUR"])
def test_foreign_currency(currency):
    """En otra moneda el precio va en su campo, y el de pesos queda en cero para que lo saque él."""
    invoice = entry_for(7, FINAL._replace(currency=currency), SUPPLIER)["invoice"]["create"]
    assert invoice["multicurrency_code"] == currency
    assert [(x["subprice"], x["multicurrency_subprice"]) for x in invoice["lines"]] == [
        ("0", "100000.00")
    ]


def test_the_rest_of_the_entry():
    entry = entry_for(7, FINAL, SUPPLIER)
    assert entry["supplier"]["search"] == "(t.siren:=:'30000000015')"
    assert entry["supplier"]["create"]["name"] == SUPPLIER.name
    assert entry["supplier"]["create"]["idprof1"] == "30000000015"
    assert entry["invoice"]["search"] == "(t.ref_supplier:=:'0003-00001207')"
    assert entry["invoice"]["create"]["ref_supplier"] == "0003-00001207"
    assert "case 7" in entry["invoice"]["create"]["note_private"]
    # las fechas viajan como segundos: al mediodía, así ningún huso horario las corre de día
    assert entry["invoice"]["create"]["date"] == 1797249600
    assert (
        "date_echeance" not in entry_for(7, FINAL._replace(due=None), SUPPLIER)["invoice"]["create"]
    )


@pytest.mark.parametrize("number", ["1' OR '1'='1", "12)", "(12", "12:3", "", "A" * 41, "12\n3"])
def test_odd_numbers_cannot_reach_the_search(number):
    """El número va adentro de una búsqueda: uno armado a propósito la podría cambiar."""
    with pytest.raises(ValueError):
        entry_for(7, FINAL._replace(number=number), SUPPLIER)


def test_what_was_saved_must_match():
    assert differences(FINAL, SAVED) == []
    assert differences(FINAL, SAVED | {"total_ttc": "121000.01"}) == ["total"]
    assert differences(FINAL, SAVED | {"multicurrency_code": "USD"}) == ["currency"]
    assert differences(FINAL, SAVED | {"ref_supplier": "0003-00001208"}) == ["number"]
    # una moneda que no conoce la guarda como pesos y no avisa
    assert differences(FINAL._replace(currency="USD"), SAVED) == ["currency"]
    dollars = SAVED | {"multicurrency_code": "USD", "total_ttc": "175450000.00"}
    assert differences(FINAL._replace(currency="USD"), dollars) == []


def test_the_dates_must_match_too():
    """Una cargada a mano con el mismo número y otra fecha no es la que se firmó."""
    assert differences(FINAL, SAVED | {"date": 1797206400 + 86400}) == ["issued"]
    for moment in (None, "", "abc", 10**20):
        assert differences(FINAL, SAVED | {"date": moment}) == ["issued"]
        assert differences(FINAL, SAVED | {"date_echeance": moment}) == ["due"]
        assert differences(FINAL._replace(due=None), SAVED | {"date_echeance": moment}) == []


def test_the_day_sent_is_the_day_that_comes_back():
    sent = entry_for(7, FINAL, SUPPLIER)["invoice"]["create"]
    assert differences(FINAL, SAVED | {k: sent[k] for k in ("date", "date_echeance")}) == []


@pytest.mark.parametrize("total", [None, "", "abc"])
def test_a_total_that_is_not_a_number_does_not_match(total):
    assert differences(FINAL, SAVED | {"total_ttc": total}) == ["total"]
