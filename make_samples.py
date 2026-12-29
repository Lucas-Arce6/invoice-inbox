"""Dibuja nuestras facturas de prueba y arma la práctica o el examen.

    python make_samples.py practice
    python make_samples.py exam

Los PDF van a `data/p07/ours/`, fuera de git: salen siempre iguales. Las respuestas y la huella de
cada uno van a `exams/`. Una vez armado, un examen no se vuelve a escribir: solo se comprueba que los
PDF sigan siendo los mismos. Antes hay que correr get_data.py.
"""

import argparse
import hashlib
import json
from collections.abc import Iterable, Sequence
from datetime import timedelta
from pathlib import Path

from get_data import FOLDER as PUBLIC
from get_data import PER_LAYOUT, load_index, local_path, save
from invoices.checks import Seen, Supplier, compact
from invoices.exams import Case, load_cases, save_cases, save_suppliers
from invoices.factory import (
    EXAM_LAYOUTS,
    PRACTICE_LAYOUTS,
    SUPPLIERS,
    TODAY,
    TRAPS,
    make,
    make_trap,
)
from invoices.idsem import EXAM, PRACTICE, SIZE, pick, truth_from

EXAMS = Path(__file__).parent / "exams"
FOLDER = Path("data/p07")
NOTHING = Seen()
ARRIVES_AFTER = timedelta(days=5)  # las públicas "llegan" cinco días después de emitidas

# De cada grupo: los diseños nuestros, cuántas buenas, la semilla y las variantes de cada trampa.
OURS = {
    "practice": (PRACTICE_LAYOUTS, 20, 7, (0,)),
    "exam": (EXAM_LAYOUTS, 30, 8, (1, 2, 3)),
}
PUBLIC_LAYOUTS = {"practice": PRACTICE, "exam": EXAM}


def ours(group: str) -> list[tuple[Case, bytes]]:
    """Nuestras facturas y las trampas de un grupo, con sus PDF."""
    layouts, count, seed, variants = OURS[group]
    made = []

    def add(name, source, layout, pdf, truth, trap=None, seen=NOTHING, today=TODAY) -> None:
        sha, file = hashlib.sha256(pdf).hexdigest(), f"ours/{group}/{name}.pdf"
        made.append((Case(name, source, layout, file, sha, today, truth, trap, seen), pdf))

    for order, one in enumerate(make(layouts, count, seed)):
        add(f"ours-{one.layout}-{order:02}", "ours", one.layout, one.pdf, one.truth)
    for order, trap in enumerate(TRAPS):
        for turn, variant in enumerate(variants):
            layout = layouts[(order + turn) % len(layouts)]
            case = make_trap(trap, layout, variant)
            name = f"trap-{trap}-{layout}-{variant}"
            add(name, "trap", layout, case.pdf, case.truth, trap, case.seen, case.today)
    return made


def public_case(stem: str, folder: Path) -> Case:
    """Una factura de IDSEM, con sus respuestas."""
    path = local_path(folder / "idsem", stem + ".pdf")
    truth = truth_from(json.loads(path.with_suffix(".json").read_text("utf-8")))
    layout, number = path.parent.name.removeprefix("template"), path.stem.removeprefix("Invoice")
    return Case(
        id=f"idsem-{layout}-{number}",
        source="idsem",
        layout=f"idsem-{layout}",
        file=path.relative_to(folder).as_posix(),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        today=truth.issued + ARRIVES_AFTER,
        truth=truth,
        trap=None,
        seen=Seen(),
    )


def public_suppliers(cases: Iterable[Case]) -> list[Supplier]:
    """La ficha de cada empresa de luz, una sola vez. Cobran por débito automático."""
    found: dict[tuple[str, str], Supplier] = {}
    for truth in (case.truth for case in cases if case.source == "idsem"):
        card = Supplier(truth.supplier, truth.tax_id, truth.currency, None, direct_debit=True)
        found.setdefault((compact(truth.supplier), compact(truth.tax_id)), card)
    return sorted(found.values())


def close(path: Path, cases: Sequence[Case]) -> None:
    """Guarda el grupo si es nuevo. Si ya estaba, comprueba que sea el mismo y no lo toca."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        save_cases(path, cases)
    elif load_cases(path) != list(cases):
        raise SystemExit(f"{path.name} ya está cerrado y lo que se dibujó ahora es distinto.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Arma la práctica o el examen.")
    parser.add_argument("group", choices=OURS)
    group = parser.parse_args().group

    index = PUBLIC / "index.json"
    if not index.exists():
        raise SystemExit("Faltan las facturas públicas: corré antes get_data.py.")
    entries = load_index(None, SIZE, index)  # ya está en el disco: no hace falta internet
    stems = [s for one in PUBLIC_LAYOUTS[group] for s in pick(entries, one, PER_LAYOUT[one])]
    cases = [public_case(stem, FOLDER) for stem in stems]
    for case, pdf in ours(group):
        save(FOLDER / case.file, pdf)
        cases.append(case)
    close(EXAMS / f"{group}.jsonl", cases)

    everything = [case for name in OURS for case in saved(name)]
    known = [SUPPLIERS[name] for name in (*PRACTICE_LAYOUTS, *EXAM_LAYOUTS)]
    save_suppliers(EXAMS / "suppliers.json", [*known, *public_suppliers(everything)])
    print(f"{group}: {len(cases)} facturas, {sum(1 for case in cases if case.trap)} con trampa.")


def saved(group: str) -> list[Case]:
    path = EXAMS / f"{group}.jsonl"
    return load_cases(path) if path.exists() else []


if __name__ == "__main__":
    main()
