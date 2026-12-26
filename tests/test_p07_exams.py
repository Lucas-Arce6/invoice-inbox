"""El examen: se guarda, se vuelve a leer igual y se nota si algo cambió."""

import hashlib
from datetime import date
from decimal import Decimal

import pytest

from invoices.checks import Seen, Supplier, invoice_key
from invoices.exams import (
    Case,
    absent,
    check,
    load_cases,
    load_suppliers,
    save_cases,
    save_suppliers,
)
from invoices.factory import TRAPS
from invoices.idsem import Truth

SUPPLIER = Supplier("Luz del Valle S.A.", "A12345678", "EUR", None, direct_debit=True)


def build(folder, order: int, source: str, layout: str, trap: str | None = None) -> Case:
    """Un caso de mentira. Para estos controles, el PDF puede ser cualquier archivo."""
    data = f"{source} {layout} {order}".encode()
    (folder / f"{layout}-{order}.pdf").write_bytes(data)
    truth = Truth(
        supplier=SUPPLIER.name if trap != "unknown" else "Nadie S.A.",
        tax_id=SUPPLIER.tax_id if trap != "unknown" else "B00000000",
        number=f"F-{order}",
        issued=date(2026, 12, 1),
        due=None,
        net=Decimal("100.00"),
        taxes=(Decimal("10.00"), Decimal("0.20")),
        total=Decimal("110.20"),
        currency="EUR",
        account=None,
    )
    seen = Seen(numbers={invoice_key("A-1", "7"): "case-1"}) if trap == "repeat" else Seen()
    sha = hashlib.sha256(data).hexdigest()
    file = f"{layout}-{order}.pdf"
    return Case(
        f"{layout}-{order}", source, layout, file, sha, date(2026, 12, 6), truth, trap, seen
    )


@pytest.fixture
def exam(tmp_path):
    cases = [build(tmp_path, n, "idsem", f"idsem-{3 + n % 3}") for n in range(120)]
    cases += [build(tmp_path, n, "ours", "ticket") for n in range(30)]
    cases += [build(tmp_path, 100 + n, "trap", "ticket", TRAPS[n % 10]) for n in range(30)]
    return cases


@pytest.fixture
def practice(tmp_path):
    return [build(tmp_path, n, "idsem", "idsem-1") for n in range(3)]


def test_cases_are_saved_and_read_back(exam, tmp_path):
    save_cases(tmp_path / "exam.jsonl", exam)
    assert load_cases(tmp_path / "exam.jsonl") == exam


def test_suppliers_are_saved_and_read_back(tmp_path):
    suppliers = [SUPPLIER, Supplier("Ñandú y Cía.", "30-00000001-5", "ARS", "0" * 22)]
    save_suppliers(tmp_path / "suppliers.json", suppliers)
    assert load_suppliers(tmp_path / "suppliers.json") == suppliers
    assert "Ñandú" in (tmp_path / "suppliers.json").read_text("utf-8")


def test_clean_exam_has_no_problems(exam, practice, tmp_path):
    assert check(exam, practice, [SUPPLIER], tmp_path) == []


def test_changed_or_missing_pdf_is_reported(exam, practice, tmp_path):
    (tmp_path / exam[0].file).write_bytes(b"otra cosa")
    (tmp_path / exam[1].file).unlink()
    problems = check(exam, practice, [SUPPLIER], tmp_path)
    assert len(problems) == 2
    assert exam[0].id in problems[0] and "cambió" in problems[0]
    assert exam[1].id in problems[1] and "falta" in problems[1]


def test_exam_and_practice_share_no_file_nor_layout(exam, practice, tmp_path):
    same_layout = [practice[0]._replace(layout="ticket")]
    assert any("ticket" in p for p in check(exam, same_layout, [SUPPLIER], tmp_path))
    same_file = [practice[0]._replace(sha256=exam[5].sha256)]
    assert any(exam[5].id in p for p in check(exam, same_file, [SUPPLIER], tmp_path))


def test_supplier_missing_from_the_list_is_reported(exam, practice, tmp_path):
    problems = check(exam, practice, [], tmp_path)
    # menos las trampas del proveedor desconocido y las del número fiscal ajeno, que son a propósito
    assert len(problems) == 180 - 3 - 3
    listed = [SUPPLIER, Supplier("Nadie S.A.", "B00000000", "EUR", None)]
    assert len(check(exam, practice, listed, tmp_path)) == 3  # esas no tienen que estar


@pytest.mark.parametrize("lost", [0, 130, 170])
def test_counts(exam, practice, tmp_path, lost):
    """120 de IDSEM, 30 nuestras y 30 trampas, tres de cada tipo."""
    assert check(exam[:lost] + exam[lost + 1 :], practice, [SUPPLIER], tmp_path) != []


def test_a_good_invoice_that_does_not_add_up_is_reported(exam, practice, tmp_path):
    exam[0] = exam[0]._replace(truth=exam[0].truth._replace(total=Decimal("999.00")))
    assert [exam[0].id in p for p in check(exam, practice, [SUPPLIER], tmp_path)] == [True]


PAPER = """Luz del Valle, S.A.   CIF: A-12345678   Factura F-7
Emitida el 1 de diciembre de 2026
Neto 100,00   IVA 10,00   Impuesto eléctrico 0,20   Total 110,20 €"""


def test_every_answer_is_on_the_paper(tmp_path):
    truth = build(tmp_path, 7, "ours", "ticket").truth
    assert absent(truth, PAPER) == []
    assert absent(truth, PAPER.replace("10,00   Impuesto eléctrico 0,20", "10,20")) == []  # sumados


@pytest.mark.parametrize(
    ("printed", "other", "field"),
    [
        ("Luz del Valle", "Gas del Valle", "supplier"),
        ("A-12345678", "A-12345679", "tax_id"),
        ("F-7", "F-8", "number"),
        ("1 de diciembre", "2 de diciembre", "issued"),
        ("Neto 100,00", "Neto 100,01", "net"),
        ("eléctrico 0,20", "eléctrico 0,30", "taxes"),
        ("110,20", "111,20", "total"),
    ],
)
def test_an_answer_that_is_not_on_the_paper_is_named(tmp_path, printed, other, field):
    """Sin mostrar el dato: así se puede revisar el examen sin leerlo."""
    truth = build(tmp_path, 7, "ours", "ticket").truth
    assert absent(truth, PAPER.replace(printed, other)) == [field]


def test_repeated_id_is_reported(exam, practice, tmp_path):
    exam[1] = exam[0]
    assert any(exam[0].id in p for p in check(exam, practice, [SUPPLIER], tmp_path))
