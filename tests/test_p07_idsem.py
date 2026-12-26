"""Traer facturas sueltas de un zip de 31 GB que está mal cerrado, sin bajarlo entero."""

import http.client
import io
import json
import struct
import urllib.error
import zipfile
from datetime import date
from decimal import Decimal

import pytest

import get_data
from invoices import idsem
from invoices.idsem import (
    EXAM,
    PRACTICE,
    DataError,
    Entry,
    pick,
    printed_codes,
    read_file,
    read_index,
    truth_from,
)

WRAP = 2**32

LABELS = {  # las que importan de Invoice0001, diseño 1
    "C1": "EDP ESPAÑA, S.A",
    "C2": "A33473752",
    "F1": "ID8475477607",
    "F3": "09 de febrero de 2016",
    "G2": "ES88262009615393621*****",
    "G3": "12 de febrero de 2016",
    "J4": "178,81",
    "J5": "191,32",
    "N5": "0,20",
    "N8": "12,31",
}


class Remote:
    """Un archivo enorme de mentira: `gap` bytes de relleno y después un zip de verdad.

    Al zip se le guardan los lugares recortados a 32 bits, como los del archivo de Zenodo.
    """

    def __init__(self, files: dict[str, bytes], gap: int):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        raw = bytearray(buffer.getvalue())
        end = raw.rfind(b"PK\5\6")
        length, start = struct.unpack("<2L", raw[end + 12 : end + 20])
        position = start
        while position < start + length:  # cada ficha del índice guarda su lugar en el byte 42
            place = struct.unpack("<L", raw[position + 42 : position + 46])[0]
            raw[position + 42 : position + 46] = struct.pack("<L", (place + gap) % WRAP)
            sizes = struct.unpack("<3H", raw[position + 28 : position + 34])
            position += 46 + sum(sizes)
        raw[end + 16 : end + 20] = struct.pack("<L", (start + gap) % WRAP)
        self.raw, self.gap, self.size, self.calls = raw, gap, gap + len(raw), 0

    def fetch(self, first: int, last: int) -> bytes:
        self.calls += 1
        filler = b"\0" * max(0, min(self.gap, last + 1) - first)
        return filler + bytes(self.raw[max(0, first - self.gap) : max(0, last + 1 - self.gap)])


def test_wrapped_offsets_are_unwrapped():
    """El segundo archivo cae después de los 4 GB: su lugar guardado da la vuelta y es chiquito."""
    files = {"a.txt": b"uno" * 50, "b.txt": b"dos" * 50, "c.txt": b"tres" * 50}
    remote = Remote(files, gap=WRAP - 40)
    entries = read_index(remote.fetch, remote.size)
    assert [entry.name for entry in entries] == list(files)
    assert entries[0].offset == WRAP - 40 and entries[1].offset > WRAP
    assert [read_file(remote.fetch, entry) for entry in entries] == list(files.values())


def test_mac_leftovers_are_ignored():
    files = {"idsem/": b"", "idsem/a.pdf": b"pdf", "__MACOSX/idsem/._a.pdf": b"resto de la Mac"}
    remote = Remote(files, gap=0)
    assert [entry.name for entry in read_index(remote.fetch, remote.size)] == ["idsem/a.pdf"]


def test_damaged_file_is_an_error():
    remote = Remote({"a.txt": b"factura" * 30}, gap=0)
    entry = read_index(remote.fetch, remote.size)[0]
    with pytest.raises(DataError):
        read_file(remote.fetch, entry._replace(crc=entry.crc ^ 1))


def test_server_sends_something_else():
    """Una página de error en vez del pedazo pedido no puede pasar por factura ni por índice."""
    remote = Remote({"a.txt": b"factura" * 30}, gap=0)
    entry = read_index(remote.fetch, remote.size)[0]

    def error_page(first, last):
        return b"<html>Too many requests</html>"

    with pytest.raises(DataError):
        read_file(error_page, entry)
    with pytest.raises(DataError):
        read_index(error_page, remote.size)


def test_truth_from_labels():
    truth = truth_from(LABELS)
    assert (truth.supplier, truth.tax_id, truth.number) == (
        "EDP ESPAÑA, S.A",
        "A33473752",
        "ID8475477607",
    )
    assert (truth.issued, truth.due) == (date(2016, 2, 9), date(2016, 2, 12))
    assert truth.net == Decimal("178.81") and truth.total == Decimal("191.32")
    assert truth.taxes == (Decimal("12.31"), Decimal("0.20"))
    assert truth.currency == "EUR"
    assert truth.account is None  # la cuenta impresa es la del cliente


@pytest.mark.parametrize("code", ["C1", "C2", "F1", "F3", "J4", "J5", "N5", "N8"])
def test_labels_without_a_required_value_are_an_error(code):
    with pytest.raises(DataError):
        truth_from(LABELS | {code: ""})


def test_due_date_may_be_missing():
    assert truth_from(LABELS | {"G3": ""}).due is None


def test_printed_codes():
    """La copia anotada dice qué datos trae impresos el diseño ("F3s" es otra forma de "F3")."""
    text = "IMPORTE: #J5 191,32 #J5 €\nEmitida #F3s 09/02/2016 \n#F3s IGIC ( #N6 7 #N6%)"
    assert printed_codes(text) == {"J5", "F3", "N6"}


def entries_for(layout: int, count: int) -> list[Entry]:
    names = [f"idsem/training/template{layout}/Invoice{n:04}" for n in range(1, count + 1)]
    files = [name + end for name in names for end in (".pdf", ".json", "_ann.pdf")]
    return [Entry(name, 0, 0, 0, 0, 8) for name in files]


def test_pick_is_repeatable_and_skips_the_seen_one():
    entries = entries_for(1, 30) + entries_for(2, 30)
    chosen = pick(entries, 1, 29)
    assert chosen == pick(list(reversed(entries)), 1, 29)
    assert len(set(chosen)) == 29 and all("/template1/" in name for name in chosen)
    assert not any(name.endswith("Invoice0001") for name in chosen)
    assert pick(entries, 1, 5) != pick(entries, 1, 5, seed=8)


def test_pick_replaces_the_unanswerable_ones_and_keeps_the_rest(monkeypatch):
    entries = entries_for(1, 30)
    before = pick(entries, 1, 10)
    monkeypatch.setattr(idsem, "UNANSWERABLE", frozenset(before[3:4]))
    after = pick(entries, 1, 10)
    assert len(after) == 10 and set(before) - set(after) == {before[3]}
    assert after == pick(entries, 1, 10)


def test_pick_needs_the_three_files():
    entries = [
        e for e in entries_for(1, 5) if e.name != "idsem/training/template1/Invoice0003.json"
    ]
    assert [name[-4:] for name in sorted(pick(entries, 1, 3))] == ["0002", "0004", "0005"]
    with pytest.raises(DataError):
        pick(entries, 1, 4)


def test_practice_and_exam_do_not_share_layouts():
    assert set(PRACTICE) & set(EXAM) == set() and set(PRACTICE) | set(EXAM) == set(range(1, 7))


def test_second_run_only_downloads_what_is_missing(tmp_path):
    names = [f"idsem/training/template1/Invoice000{n}" for n in (2, 3)]
    files = {n + end: n.encode() for n in names for end in (".pdf", ".json", "_ann.pdf")}
    remote = Remote(files, gap=0)
    entries = read_index(remote.fetch, remote.size)
    get_data.download(remote.fetch, entries, names, tmp_path)
    assert (tmp_path / "template1" / "Invoice0002_ann.pdf").read_bytes() == names[0].encode()
    (tmp_path / "template1" / "Invoice0003.json").unlink()
    before = remote.calls
    get_data.download(remote.fetch, entries, names, tmp_path)
    assert remote.calls == before + 1
    assert len(list((tmp_path / "template1").iterdir())) == 6  # sin temporales olvidados


def test_index_is_saved_and_read_back(tmp_path):
    remote = Remote({"a.txt": b"uno", "b.txt": b"dos"}, gap=0)
    path = tmp_path / "index.json"
    first = get_data.load_index(remote.fetch, remote.size, path)
    calls = remote.calls
    assert get_data.load_index(remote.fetch, remote.size, path) == first
    assert remote.calls == calls and json.loads(path.read_text("utf-8"))


class Answer(io.BytesIO):
    """Lo que devuelve el servidor. Si `cut`, se corta a mitad de camino."""

    def __init__(self, data: bytes, status: int = 206, cut: bool = False):
        super().__init__(data)
        self.status, self.cut = status, cut

    def read(self, *args):
        if self.cut:
            raise http.client.IncompleteRead(b"la mit")
        return super().read(*args)


def too_many(wait: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("url", 429, "Too many requests", {"Retry-After": wait}, None)


@pytest.fixture
def server(monkeypatch):
    """Un servidor de mentira: contesta lo que haya en la lista, y anota cuánto se esperó."""
    answers, waits = [], []

    def urlopen(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(get_data.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(get_data.time, "sleep", waits.append)
    return answers, waits


@pytest.mark.parametrize(
    "failure", [Answer(b"", cut=True), TimeoutError(), ConnectionResetError(), too_many("3")]
)
def test_a_cut_connection_is_tried_again(server, failure):
    answers, waits = server
    answers += [failure, Answer(b"entero")]
    assert get_data.fetch(0, 5) == b"entero" and len(waits) == 1


def test_waits_as_long_as_the_server_asks(server):
    answers, waits = server
    answers += [too_many("60"), Answer(b"entero")]
    get_data.fetch(0, 5)
    assert waits == [60]


def test_a_server_that_never_answers_is_an_error(server):
    answers, _ = server
    answers += [TimeoutError() for _ in range(get_data.TRIES)]
    with pytest.raises(DataError):
        get_data.fetch(0, 5)


def test_a_server_that_sends_the_whole_file_is_an_error(server):
    """Sin pedacitos (código 200) mandaría los 31 GB."""
    answers, _ = server
    answers += [Answer(b"todo", status=200)]
    with pytest.raises(DataError):
        get_data.fetch(0, 5)
