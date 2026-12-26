"""Los casos con los que se practica y se rinde: cada PDF con sus respuestas y su huella.

Los PDF no viajan con el proyecto. Acá se guarda la huella de cada uno (un número que cambia si
cambia una sola letra), así cualquiera puede comprobar que rinde el mismo examen.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

from .checks import Seen, Supplier, compact
from .idsem import Truth
from .values import MONTHS, ValueProblem, amount, date_of, same_text

SIZES = {"idsem": 120, "ours": 30, "trap": 30}
TRAPS_OF_EACH = 3

ANY_AMOUNT = re.compile(r"-?\d[\d.,]*")
ANY_DATE = re.compile(
    r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}([/.-])\d{1,2}\1\d{4}"
    rf"|\d{{1,2}} DE (?:{'|'.join(MONTHS)}) DEL? \d{{4}}"
)


class Case(NamedTuple):
    """Una factura para corregir. `file` es la ruta del PDF adentro de `data/p07/`."""

    id: str
    source: str  # "idsem", "ours" o "trap"
    layout: str
    file: str
    sha256: str
    today: date  # el día en que "llegó"
    truth: Truth
    trap: str | None
    seen: Seen  # lo que ya había llegado antes


def to_row(case: Case) -> dict:
    """El caso como se guarda: fechas e importes van como texto, para que sigan siendo exactos."""
    truth = case.truth._asdict() | {"taxes": [str(tax) for tax in case.truth.taxes]}
    seen = {"files": case.seen.files, "numbers": [[*k, v] for k, v in case.seen.numbers.items()]}
    return case._asdict() | {"truth": truth, "seen": seen}


def from_row(row: dict) -> Case:
    raw = row["truth"]
    truth = Truth(**raw)._replace(
        issued=date.fromisoformat(raw["issued"]),
        due=date.fromisoformat(raw["due"]) if raw["due"] else None,
        net=Decimal(raw["net"]),
        taxes=tuple(Decimal(tax) for tax in raw["taxes"]),
        total=Decimal(raw["total"]),
    )
    numbers = {(tax_id, number): case for tax_id, number, case in row["seen"]["numbers"]}
    seen = Seen(files=row["seen"]["files"], numbers=numbers)
    return Case(**row)._replace(today=date.fromisoformat(row["today"]), truth=truth, seen=seen)


def save_cases(path: Path, cases: Iterable[Case]) -> None:
    rows = (json.dumps(to_row(case), ensure_ascii=False, default=str) for case in cases)
    path.write_text("".join(f"{row}\n" for row in rows), "utf-8", newline="\n")


def load_cases(path: Path) -> list[Case]:
    return [from_row(json.loads(line)) for line in path.read_text("utf-8").splitlines()]


def save_suppliers(path: Path, suppliers: Iterable[Supplier]) -> None:
    rows = [json.dumps(supplier._asdict(), ensure_ascii=False) for supplier in suppliers]
    path.write_text("[\n  " + ",\n  ".join(rows) + "\n]\n", "utf-8", newline="\n")


def load_suppliers(path: Path) -> list[Supplier]:
    return [Supplier(**row) for row in json.loads(path.read_text("utf-8"))]


def understood[T](pattern: re.Pattern, flat: str, understand: Callable[[str], T]) -> set[T]:
    """Los valores que hay en el papel, estén donde estén."""
    found = set()
    for match in pattern.finditer(flat):
        try:
            found.add(understand(match[0].rstrip(".,")))
        except ValueProblem:
            continue
    return found


def absent(truth: Truth, text: str) -> list[str]:
    """Las respuestas que no están en el texto del PDF: nadie podría contestarlas.

    Devuelve el nombre del dato y no lo que dice: así se revisa el examen sin leerlo.
    """
    flat, letters = same_text(text), compact(text)
    amounts, dates = understood(ANY_AMOUNT, flat, amount), understood(ANY_DATE, flat, date_of)
    there = {
        name: compact(getattr(truth, name)) in letters for name in ("supplier", "tax_id", "number")
    }
    there["issued"] = truth.issued in dates
    there["due"] = truth.due is None or truth.due in dates
    there["net"], there["total"] = truth.net in amounts, truth.total in amounts
    there["taxes"] = amounts >= set(truth.taxes) or sum(truth.taxes) in amounts
    there["account"] = truth.account is None or compact(truth.account) in letters
    return [name for name, ok in there.items() if not ok]


def check(
    cases: Sequence[Case], practice: Sequence[Case], suppliers: Sequence[Supplier], folder: Path
) -> list[str]:
    """Lo que está mal en el examen, en criollo. Vacía, si se puede rendir."""
    problems = []
    known = {(compact(one.name), compact(one.tax_id)) for one in suppliers}
    practiced = {case.sha256 for case in practice}
    for case in cases:
        path, truth = folder / case.file, case.truth
        if not path.exists():
            problems.append(f"{case.id}: falta el PDF ({case.file})")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != case.sha256:
            problems.append(f"{case.id}: el PDF cambió desde que se cerró el examen")
        if case.sha256 in practiced:
            problems.append(f"{case.id}: el mismo archivo está en la práctica")
        listed = (compact(truth.supplier), compact(truth.tax_id)) in known
        if case.trap == "unknown" and listed:
            problems.append(f"{case.id}: el proveedor desconocido está en la lista")
        if case.trap not in ("unknown", "tax_id") and not listed:
            problems.append(f"{case.id}: el proveedor no está en la lista")
        if case.trap != "sum" and truth.net + sum(truth.taxes) != truth.total:
            problems.append(f"{case.id}: los importes de la respuesta no suman")

    shared = {case.layout for case in cases} & {case.layout for case in practice}
    problems += [f"el diseño {layout} también está en la práctica" for layout in sorted(shared)]
    ids = Counter(case.id for case in cases)
    problems += [f"{name}: está {count} veces" for name, count in ids.items() if count > 1]
    sizes = Counter(case.source for case in cases)
    for source, size in SIZES.items():
        if sizes[source] != size:
            problems.append(f"hay {sizes[source]} casos de {source!r} y tienen que ser {size}")
    traps = Counter(case.trap for case in cases if case.trap)
    for trap, count in sorted(traps.items()):
        if count != TRAPS_OF_EACH:
            problems.append(f"hay {count} trampas {trap!r} y tienen que ser {TRAPS_OF_EACH}")
    return problems
