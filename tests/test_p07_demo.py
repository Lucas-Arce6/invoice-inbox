"""La demo repite lo que contesta la API: que siga siendo cierto, y que no se le escape nada."""

import json
import re

import pytest

from invoices.readers import SAMPLES
from record_demo import AS_IT_CAME, DEMO, FIRST, HINTS, MAILS, REPEATED, record, written


@pytest.fixture(scope="module")
def said() -> str:
    return DEMO.read_text("utf-8")


def test_the_demo_says_what_the_api_says(said):
    assert written(record()) == said, "La API cambió: correr record_demo.py"


def test_only_samples(said):
    cases = json.loads(said)["cases"]
    files = [scenes[AS_IT_CAME]["invoice"]["file_name"] for scenes in cases.values()]
    assert files == [f"{name}.pdf" for name in MAILS]
    assert set(files) == {path.name for path in SAMPLES.glob("*.pdf")}
    assert MAILS[FIRST - 1] == MAILS[REPEATED - 1]
    assert set(HINTS) <= set(MAILS)


def test_no_keys_or_paths(said):
    assert set(re.findall(r"[\w.]+@[\w.]+", said)) == {"billing@supplier.test"}
    assert not re.search(
        r"[A-Za-z]:[\\/]|/home|/Users|localhost|127\.0\.0\.1|api.?key", said, re.IGNORECASE
    )


def test_at_most_one_thing_changes_each_invoice(said):
    """La demo elige la escena por lo último que pasó: con dos juntas, mostraría una combinación que
    no se grabó."""
    assert all(len(scenes) <= 2 for scenes in json.loads(said)["cases"].values())


def test_every_hint_can_be_done(said):
    """Lo que se propone corregir queda listo para firmar."""
    for name, scenes in zip(MAILS, json.loads(said)["cases"].values(), strict=True):
        if name in HINTS and HINTS[name].values:
            assert "loaded" in scenes[AS_IT_CAME]["answers"][1], name
