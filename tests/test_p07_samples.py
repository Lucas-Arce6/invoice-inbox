"""El programa que arma la práctica y el examen."""

import hashlib
import json
from datetime import date

import pytest
from test_p07_idsem import LABELS

import make_samples
from invoices.exams import load_cases
from invoices.factory import EXAM_LAYOUTS, PRACTICE_LAYOUTS, TRAPS


def test_practice_has_twenty_good_ones_and_one_trap_of_each():
    made = make_samples.ours("practice")
    cases = [case for case, _ in made]
    assert len({case.id for case in cases}) == len({case.file for case in cases}) == 30
    assert [case.trap for case in cases if case.trap] == list(TRAPS)
    good = [case.layout for case in cases if not case.trap]
    assert [good.count(layout) for layout in PRACTICE_LAYOUTS] == [5, 5, 5, 5]
    assert all(hashlib.sha256(pdf).hexdigest() == case.sha256 for case, pdf in made)


def test_exam_has_thirty_good_ones_and_three_traps_of_each():
    made = make_samples.ours("exam")
    cases = [case for case, _ in made]
    assert len({case.id for case in cases}) == len({case.sha256 for case in cases}) == 60
    traps = [case.trap for case in cases if case.trap]
    assert {traps.count(trap) for trap in TRAPS} == {3} and len(traps) == 30
    good = [case.layout for case in cases if not case.trap]
    assert [good.count(layout) for layout in EXAM_LAYOUTS] == [8, 8, 7, 7]
    assert {case.layout for case in cases} == set(EXAM_LAYOUTS)


def test_public_invoice_arrives_five_days_after_it_was_issued(tmp_path):
    folder = tmp_path / "idsem" / "template1"
    folder.mkdir(parents=True)
    (folder / "Invoice0002.pdf").write_bytes(b"pdf")
    (folder / "Invoice0002.json").write_text(json.dumps(LABELS), "utf-8")
    case = make_samples.public_case("idsem/training/template1/Invoice0002", tmp_path)
    assert (case.id, case.layout, case.file) == (
        "idsem-1-0002",
        "idsem-1",
        "idsem/template1/Invoice0002.pdf",
    )
    assert case.today == date(2016, 2, 14) and case.trap is None and case.source == "idsem"


def test_public_suppliers_are_paid_by_direct_debit_and_listed_once():
    truth = make_samples.ours("practice")[0][0].truth
    cases = [case for case, _ in make_samples.ours("practice")]
    twice = [
        case._replace(source="idsem", truth=truth._replace(supplier=name, tax_id="A-1"))
        for case, name in zip(cases, ("Luz S.A.", "LUZ SA", "Gas S.A."))
    ]
    listed = make_samples.public_suppliers(cases + twice)
    assert [one.name for one in listed] == ["Gas S.A.", "Luz S.A."]
    assert all(one.direct_debit and one.account is None for one in listed)


def test_a_closed_set_is_not_written_again(tmp_path):
    cases = [case for case, _ in make_samples.ours("practice")]
    path = tmp_path / "practice.jsonl"
    make_samples.close(path, cases)
    before = path.read_bytes()
    make_samples.close(path, cases)  # iguales: no pasa nada
    with pytest.raises(SystemExit):
        make_samples.close(path, [cases[0]._replace(sha256="otra"), *cases[1:]])
    assert path.read_bytes() == before and load_cases(path) == cases
