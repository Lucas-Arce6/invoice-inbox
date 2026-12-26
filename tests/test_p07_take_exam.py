"""Rendir: una vez cada lector, sobre el examen que se cerró, y la nota sale de lo guardado."""

import importlib.util
from pathlib import Path

import pytest

from invoices.exams import save_cases
from invoices.reader import Read
from invoices.runs import load_run

HERE = Path(__file__).parents[1]


def program(name: str):
    """Se carga por su ruta: otros proyectos tienen programas con nombres parecidos."""
    spec = importlib.util.spec_from_file_location(f"p07_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


take_exam, grade_exam = program("take_exam"), program("grade_exam")


class Blank:
    """Un lector que entrega todo en blanco y cuenta cuántas veces lo hicieron leer."""

    def __init__(self):
        self.opened = self.read = 0

    def open(self, name, suppliers, config):
        self.opened += 1
        return self

    def __call__(self, texts):
        self.read += len(texts)
        return [Read(None, (), ())] * len(texts)


@pytest.fixture
def reader(monkeypatch, tmp_path):
    """Un examen de dos facturas de verdad, dibujadas acá, y un lector de mentira."""
    from test_p07_runs import FOLDER, a_case

    from invoices.factory import PRACTICE_LAYOUTS, make

    drawn = make(PRACTICE_LAYOUTS, 2, 7)
    cases = [a_case(f"good-{i}", one.pdf, one.layout, one.truth) for i, one in enumerate(drawn)]
    exams = tmp_path / "exams"
    exams.mkdir()
    save_cases(exams / "exam.jsonl", cases)
    save_cases(exams / "practice.jsonl", [])
    (exams / "suppliers.json").write_text("[]", "utf-8")
    fake = Blank()
    monkeypatch.setattr(take_exam, "EXAMS", exams)
    monkeypatch.setattr(take_exam, "FOLDER", FOLDER)
    monkeypatch.setattr(take_exam, "CORES", 1)
    monkeypatch.setattr(take_exam, "open_reader", fake.open)
    monkeypatch.setattr(take_exam, "check", lambda *_: [])
    return fake


def test_exam_is_taken_once(reader, tmp_path, capsys):
    take_exam.main(["--reader", "rules"])
    before = (tmp_path / "exams/results/rules.jsonl").read_bytes()
    take_exam.main(["--reader", "rules"])
    assert reader.opened == 1 and reader.read == 2
    assert (tmp_path / "exams/results/rules.jsonl").read_bytes() == before
    assert "ya rindió" in capsys.readouterr().out


def test_changed_exam_is_refused(reader, monkeypatch, tmp_path):
    monkeypatch.setattr(take_exam, "check", lambda *_: ["good-0: el PDF cambió"])
    with pytest.raises(SystemExit, match="el PDF cambió"):
        take_exam.main(["--reader", "rules"])
    assert reader.opened == 0 and not (tmp_path / "exams/results").exists()


def test_rehearsal_stays_away_from_the_exam(reader, tmp_path):
    take_exam.main(["--reader", "rules", "--rehearsal"])
    assert not (tmp_path / "exams/results").exists()
    card, _ = load_run(Path("runs/p07/ensayo-rules.jsonl"))
    assert card["cases"] != take_exam.card_for("rules", tmp_path / "exams/exam.jsonl")["cases"]


def test_grade_refuses_other_papers(reader, monkeypatch, tmp_path):
    monkeypatch.setattr(grade_exam, "EXAMS", tmp_path / "exams")
    monkeypatch.setattr(grade_exam, "check", lambda *_: ["good-0: el PDF cambió"])
    with pytest.raises(SystemExit, match="el PDF cambió"):
        grade_exam.main([])


def test_grade_needs_both_readers_to_finish(reader, monkeypatch, tmp_path):
    monkeypatch.setattr(grade_exam, "EXAMS", tmp_path / "exams")
    monkeypatch.setattr(grade_exam, "check", lambda *_: [])
    take_exam.main(["--reader", "rules"])
    with pytest.raises(SystemExit, match="ai"):
        grade_exam.main([])
