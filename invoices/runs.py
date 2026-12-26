"""Leer una sola vez y guardar cada lectura: la nota se pone después, con lo guardado.

El archivo empieza con una ficha que dice con qué se leyó (el lector, sus perillas, la huella de su
código y la de las facturas). Sigue un renglón por factura, guardado apenas termina: si se corta la
luz, se retoma desde ahí. Con otra ficha no se puede seguir, porque serían dos exámenes mezclados.
"""

import hashlib
import json
import os
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial
from itertools import batched
from pathlib import Path

from .checks import Reading, Supplier
from .exams import Case
from .pdf import PdfProblem, read_pdf
from .reader import Read, ReaderError, read_all
from .report import Attempt, attempt
from .rules import rules_reader

HERE = Path(__file__).parent
REHEARSALS = Path("runs/p07")
CODE = {  # de qué archivos depende lo que lee cada uno
    "rules": ("rules.py", "checks.py", "values.py", "pdf.py"),
    "ai": ("reader.py", "local.py", "checks.py", "values.py", "pdf.py"),
}

type ReadMany = Callable[[Sequence[str]], list[Read]]  # de los textos a las lecturas, en orden


class RunError(Exception):
    """No se puede seguir leyendo, o no se puede usar lo que se leyó."""


# --- El archivo -------------------------------------------------------------------------------


def digest(paths: Sequence[Path]) -> str:
    """La huella de unos archivos de texto. No cambia si Git les cambia los fines de renglón."""
    whole = hashlib.sha256()
    for path in paths:
        whole.update(path.read_text("utf-8").encode("utf-8") + b"\0")
    return whole.hexdigest()


def card_for(reader: str, cases: Path, config: object = None) -> dict:
    """Con qué se lee. Si algo de esto cambia, es otra lectura."""
    return {
        "reader": reader,
        "cases": digest([cases]),
        "code": digest([HERE / name for name in CODE[reader]]),
        **(asdict(config) if config else {}),
    }


def saved_at(reader: str, exams: Path, rehearsal: bool = False) -> Path:
    """Dónde quedan las lecturas del examen de cada lector. Las de un ensayo, lejos."""
    return REHEARSALS / f"ensayo-{reader}.jsonl" if rehearsal else exams / f"results/{reader}.jsonl"


def to_line(read: Read, seconds: float) -> dict:
    """La lectura como se guarda, con lo que escribió el modelo y lo que tardó."""
    reading = read.reading._asdict() if read.reading else None
    return {
        "reading": reading,
        "written": read.written,
        "again": read.again,
        "seconds": round(seconds, 2),
    }


def reading_of(line: Mapping) -> Reading | None:
    raw = line["reading"]
    return Reading(**raw)._replace(taxes=tuple(raw["taxes"])) if raw else None


def _load(path: Path) -> tuple[dict, dict[str, dict]]:
    """La ficha y los renglones enteros. Uno cortado por la mitad se ignora: se lee de nuevo."""
    rows = []
    for row in path.read_bytes().split(b"\n"):  # en bytes: el corte pudo caer en medio de una "ñ"
        try:
            rows.append(json.loads(row))
        except ValueError:
            continue
    if not rows or "card" not in rows[0]:
        raise RunError(f"{path.name} no tiene su ficha")
    return rows[0]["card"], {row.pop("id"): row for row in rows[1:]}


def load_run(path: Path) -> tuple[dict, dict[str, dict]]:
    """La ficha de una lectura y el renglón de cada factura."""
    if not path.exists():
        raise RunError(f"falta {path}")
    return _load(path)


def _row(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False) + "\n"


class Run:
    """Una lectura en marcha."""

    def __init__(self, path: Path, card: dict):
        self.path, self.lines = path, {}
        if path.exists():
            before, self.lines = _load(path)
            if changed := sorted(k for k in before | card if before.get(k) != card.get(k)):
                raise RunError(f"{path.name} se leyó con otra cosa: cambió {', '.join(changed)}")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Se escribe de nuevo lo que estaba entero: así no queda un renglón cortado en el medio.
        rows = [{"card": card}, *({"id": name} | line for name, line in self.lines.items())]
        draft = path.with_name(path.name + ".tmp")
        with draft.open("w", encoding="utf-8", newline="\n") as file:
            file.writelines(map(_row, rows))
            file.flush()
            os.fsync(file.fileno())  # que esté en el disco antes de pisar el archivo bueno
        draft.replace(path)

    def add(self, name: str, line: dict) -> None:
        """Guarda una factura leída. Cada una se lee una sola vez."""
        if name in self.lines:
            raise RunError(f"{name} ya estaba leída")
        with self.path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(_row({"id": name} | line))
        self.lines[name] = line


# --- Leer -------------------------------------------------------------------------------------


def open_reader(name: str, suppliers: Sequence[Supplier], config: object = None) -> ReadMany:
    """Prepara un lector. Las reglas conocen a los proveedores; al modelo no se le dicen."""
    if name == "ai":
        from .local import LocalModel  # carga PyTorch: solo cuando hace falta

        return partial(read_all, model=LocalModel(config))
    rules = rules_reader(suppliers)

    def read_one(text: str) -> Read:
        try:
            return Read(rules(text), (), ())
        except Exception:  # noqa: BLE001 — en un diseño nuevo se pueden romper: va a una persona
            return Read(None, (), ())

    return lambda texts: [read_one(text) for text in texts]


def text_of(case: Case, folder: Path) -> str | None:
    """El texto del papel, o `None` si no trae: a esas las mira una persona."""
    data = (folder / case.file).read_bytes()
    try:
        return read_pdf(data)
    except PdfProblem:
        return None


def spread[T](work: Callable[[Case], T], cases: Sequence[Case], cores: int) -> list[T]:
    """El mismo trabajo sobre cada factura, repartido entre los núcleos."""
    if cores == 1:
        return [work(case) for case in cases]
    with ProcessPoolExecutor(cores) as pool:
        return list(pool.map(work, cases, chunksize=5))


def take(
    cases: Sequence[Case],
    reader: ReadMany,
    run: Run,
    folder: Path,
    at_once: int = 8,
    cores: int = 1,
    tell: Callable[[int, int], None] = lambda done, total: None,
) -> None:
    """Lee las que faltan, de a tandas, y guarda cada tanda apenas termina."""
    left = [case for case in cases if case.id not in run.lines]
    found = spread(partial(text_of, folder=folder), left, cores)
    texts = {case.id: text for case, text in zip(left, found, strict=True)}
    for case in left:
        if texts[case.id] is None:
            run.add(case.id, to_line(Read(None, (), ()), 0))
    # Las de largo parecido van juntas: en la placa, todas ocupan lo que la más larga.
    whole = [case for case in left if texts[case.id] is not None]
    whole.sort(key=lambda case: -len(texts[case.id]))
    for group in batched(whole, at_once):
        start = time.perf_counter()
        reads = reader([texts[case.id] for case in group])
        seconds = (time.perf_counter() - start) / len(group)
        for case, read in zip(group, reads, strict=True):
            run.add(case.id, to_line(read, seconds))
        tell(len(run.lines), len(cases))


# --- Poner la nota con lo guardado ------------------------------------------------------------


def _judge(
    case: Case, lines: Mapping[str, dict], suppliers: Sequence[Supplier], folder: Path
) -> Attempt:
    reading = reading_of(lines[case.id])

    def say_it_again(text: str) -> Reading:
        if reading is None:
            raise ReaderError("no hubo lectura")
        return reading

    return attempt([case], say_it_again, suppliers, folder)[0]


def replay(
    cases: Sequence[Case],
    lines: Mapping[str, dict],
    suppliers: Sequence[Supplier],
    folder: Path,
    cores: int = 1,
) -> list[Attempt]:
    """Pasa las lecturas guardadas por los controles de siempre, como si se leyera ahora."""
    if missing := [case.id for case in cases if case.id not in lines]:
        raise RunError(f"faltan {len(missing)} lecturas: no se puede poner la nota")
    return spread(partial(_judge, lines=lines, suppliers=suppliers, folder=folder), cases, cores)
