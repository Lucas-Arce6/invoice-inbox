"""Le toma la práctica a un lector y muestra la nota, con los controles y sin ellos.

    python practice.py --reader rules
    python practice.py --reader rules --errors   # y qué falló en cada una

La práctica se puede repetir las veces que haga falta: con ella se ajustan los lectores. El examen es
otro, está cerrado y cada lector lo rinde una sola vez.
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from invoices.exams import load_cases, load_suppliers
from invoices.report import Attempt, attempt, box, score, table, wrong_fields
from invoices.rules import rules_reader

EXAMS = Path(__file__).parent / "exams"
FOLDER = Path("data/p07")
READERS = {"rules": rules_reader}
CORES = 6


def solve(part: list, reader: str) -> list[Attempt]:
    """Una tanda de facturas, en otro núcleo: sacar el texto de un PDF es lo que más tarda."""
    suppliers = load_suppliers(EXAMS / "suppliers.json")
    return attempt(part, READERS[reader](suppliers), suppliers, FOLDER)


def explain(one: Attempt) -> str:
    """Un renglón por factura que no pasó sola y bien."""
    case, verdict = one
    wrong = wrong_fields(case.truth, verdict.reading) if verdict.reading else ["no se leyó"]
    parts = [case.id]
    if verdict.stopped_by:
        parts.append(f"la frenó: {', '.join(verdict.stopped_by)}")
    if wrong and not case.trap:
        parts.append(f"mal leído: {', '.join(wrong)}")
    return " · ".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="La nota de un lector en la práctica.")
    parser.add_argument("--reader", choices=READERS, default="rules")
    parser.add_argument("--errors", action="store_true", help="muestra qué falló en cada factura")
    args = parser.parse_args()

    cases = load_cases(EXAMS / "practice.jsonl")
    if missing := [case.file for case in cases if not (FOLDER / case.file).exists()]:
        raise SystemExit(
            f"Faltan {len(missing)} facturas: corré get_data.py y make_samples.py (están fuera de git)."
        )
    parts = [cases[start::CORES] for start in range(CORES)]
    with ProcessPoolExecutor(CORES) as pool:
        attempts = [
            one for part in pool.map(partial(solve, reader=args.reader), parts) for one in part
        ]
    attempts.sort(key=lambda one: one.case.id)

    for with_checks, title in ((True, "Con los controles"), (False, "Sin los controles")):
        print(f"\n{title}\n{table(score(attempts, with_checks))}")
    stops = Counter(
        rule for one in attempts if not one.case.trap for rule in one.verdict.stopped_by
    )
    if stops:
        print(
            "\nQué frenó a las buenas:", ", ".join(f"{rule} {n}" for rule, n in stops.most_common())
        )
    if args.errors:
        for one in attempts:
            if box(one, with_checks=True) not in ("alone_ok", "traps_stopped"):
                print("  " + explain(one))


if __name__ == "__main__":
    main()
