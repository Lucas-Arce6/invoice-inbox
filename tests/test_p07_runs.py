"""Guardar cada lectura: que un corte no arruine nada y que nadie rinda dos veces sin querer."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from invoices.checks import Reading, Seen
from invoices.exams import Case
from invoices.factory import PRACTICE_LAYOUTS, SUPPLIERS, TODAY, make, make_trap, printed
from invoices.reader import Read
from invoices.report import attempt
from invoices.runs import (
    Run,
    RunError,
    card_for,
    load_run,
    open_reader,
    reading_of,
    replay,
    take,
    to_line,
)

KNOWN = tuple(SUPPLIERS.values())
FOLDER = Path("data")
RUN = Path("runs/try.jsonl")
CARD = {"reader": "ai", "thinking": 0}
READING = Reading(
    "Ferretería El Quetzal Azul S.A.",
    "30-00000002-3",
    "0012-00055301",
    "17/11/2026",
    None,
    "1.656.786,01",
    ("243.547,54", "52.188,76"),
    "1.952.522,31",
    "$",
    None,
)


def a_case(name: str, pdf: bytes, layout: str, truth, trap=None) -> Case:
    """Un caso en la carpeta del test, con su PDF escrito."""
    FOLDER.mkdir(exist_ok=True)
    (FOLDER / f"{name}.pdf").write_bytes(pdf)
    sha = hashlib.sha256(pdf).hexdigest()
    return Case(name, "ours", layout, f"{name}.pdf", sha, TODAY, truth, trap, Seen())


@pytest.fixture
def cases():
    """Tres buenas y una foto sin texto."""
    good = [
        a_case(f"good-{order}", one.pdf, one.layout, one.truth)
        for order, one in enumerate(make(PRACTICE_LAYOUTS, 3, 7))
    ]
    scan = make_trap("scan", PRACTICE_LAYOUTS[0], 0)
    return [*good, a_case("scan", scan.pdf, PRACTICE_LAYOUTS[0], scan.truth, "scan")]


class Perfect:
    """Un lector que contesta bien y anota cuánto le hicieron leer."""

    def __init__(self, cases):
        self.answers = [printed(case.truth, case.layout) for case in cases if not case.trap]
        self.read = 0

    def __call__(self, texts):
        self.read += len(texts)
        found = [next(one for one in self.answers if one.number in text) for text in texts]
        return [Read(reading, ("...",), ()) for reading in found]


# --- El archivo ---


def test_reading_survives_the_file():
    run = Run(RUN, CARD)
    run.add("a", to_line(Read(READING, ("ñ", "€"), ("due",)), 1.234))
    run.add("b", to_line(Read(None, (), ()), 1))
    card, lines = load_run(RUN)
    assert card == CARD and list(lines) == ["a", "b"]
    assert reading_of(lines["a"]) == READING and reading_of(lines["b"]) is None
    assert lines["a"]["written"] == ["ñ", "€"] and lines["a"]["again"] == ["due"]
    assert lines["a"]["seconds"] == 1.23


def test_half_written_line_is_read_again():
    run = Run(RUN, CARD)
    run.add("a", to_line(Read(READING, (), ()), 1))
    with RUN.open("a", encoding="utf-8") as file:
        file.write('{"id": "b", "reading": {"supp')
    again = Run(RUN, CARD)
    assert list(again.lines) == ["a"]
    again.add("b", to_line(Read(READING, (), ()), 1))
    assert list(load_run(RUN)[1]) == ["a", "b"]


def test_cut_in_the_middle_of_a_letter():
    """La "ñ" y el "€" ocupan más de un byte: el corte puede caer adentro."""
    run = Run(RUN, CARD)
    run.add("a", to_line(Read(READING, ("ñ",), ()), 1))
    with RUN.open("ab") as file:
        file.write('{"id": "b", "written": ["ñ'.encode()[:-1])
    again = Run(RUN, CARD)
    assert list(again.lines) == ["a"] and again.lines["a"]["written"] == ["ñ"]


def test_other_settings_are_refused():
    Run(RUN, CARD)
    with pytest.raises(RunError, match="thinking"):
        Run(RUN, CARD | {"thinking": 400})
    assert load_run(RUN)[0] == CARD


def test_same_case_is_never_written_twice():
    run = Run(RUN, CARD)
    run.add("a", to_line(Read(READING, (), ()), 1))
    with pytest.raises(RunError, match="a"):
        run.add("a", to_line(Read(None, (), ()), 1))


def test_missing_or_broken_file_is_an_error():
    with pytest.raises(RunError):
        load_run(RUN)
    RUN.parent.mkdir()
    RUN.write_text("nothing here\n", "utf-8")
    with pytest.raises(RunError):
        load_run(RUN)


def test_card_changes_with_the_cases_and_the_settings():
    Path("exam.jsonl").write_text("one", "utf-8")
    Path("practice.jsonl").write_text("two", "utf-8")
    card = card_for("rules", Path("exam.jsonl"))
    assert card == card_for("rules", Path("exam.jsonl"))
    assert card != card_for("rules", Path("practice.jsonl"))
    assert card["code"] != card_for("ai", Path("exam.jsonl"))["code"]
    assert json.loads(json.dumps(card)) == card


# --- Leer y poner la nota con lo guardado ---


def test_resumes_without_reading_twice(cases):
    reader = Perfect(cases)
    take(cases[:2], reader, Run(RUN, CARD), FOLDER)
    assert reader.read == 2
    take(cases, reader, Run(RUN, CARD), FOLDER)
    assert reader.read == 3  # la tercera; la foto no tiene nada para leer
    assert set(load_run(RUN)[1]) == {case.id for case in cases}


def test_saves_as_it_goes(cases):
    """Si se corta en la segunda tanda, la primera ya está guardada."""
    reader = Perfect(cases)

    def breaks(texts):
        if reader.read:
            raise KeyboardInterrupt
        return reader(texts)

    with pytest.raises(KeyboardInterrupt):
        take(cases, breaks, Run(RUN, CARD), FOLDER, at_once=1)
    readings = [reading_of(line) for line in load_run(RUN)[1].values()]
    assert sum(reading is not None for reading in readings) == 1


def test_replay_gives_the_same_verdict_as_reading(cases):
    reader = Perfect(cases)
    run = Run(RUN, CARD)
    take(cases, reader, run, FOLDER)
    direct = attempt(cases, lambda text: reader([text])[0].reading, KNOWN, FOLDER)
    assert replay(cases, load_run(RUN)[1], KNOWN, FOLDER) == direct
    assert [one.verdict.alone for one in direct] == [True, True, True, False]
    assert direct[3].verdict.stopped_by == ("unreadable",)


def test_missing_reading_goes_to_a_person(cases):
    lines = {cases[0].id: to_line(Read(None, ("what?",), ()), 1)}
    (one,) = replay(cases[:1], lines, KNOWN, FOLDER)
    assert not one.verdict.alone and one.verdict.stopped_by == ("reader",)


def test_replay_needs_every_case(cases):
    with pytest.raises(RunError, match="faltan 4"):
        replay(cases, {}, KNOWN, FOLDER)


def test_missing_pdf_is_an_error_and_not_a_case_for_a_person(cases):
    shutil.rmtree(FOLDER)
    with pytest.raises(FileNotFoundError):
        take(cases, Perfect(cases), Run(RUN, CARD), FOLDER)


def test_rules_read_through_the_same_door(cases):
    take(cases, open_reader("rules", KNOWN), Run(RUN, CARD), FOLDER)
    attempts = replay(cases, load_run(RUN)[1], KNOWN, FOLDER)
    assert [one.verdict.alone for one in attempts] == [True, True, True, False]


def test_rules_that_break_give_no_reading(monkeypatch):
    """En el examen hay diseños nuevos: si las reglas se rompen con uno, los demás siguen."""

    def breaks(text):
        raise ValueError(text)

    monkeypatch.setattr("invoices.runs.rules_reader", lambda suppliers: breaks)
    assert open_reader("rules", KNOWN)(["a", "b"]) == [Read(None, (), ())] * 2
