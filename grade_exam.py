"""Pone la nota del examen con las lecturas guardadas. No lee ninguna factura de nuevo.

    python grade_exam.py
    python grade_exam.py --rehearsal   # la del ensayo

Muestra, de cada lector, la nota con los controles y sin ellos, qué datos leyó mal, qué controles
frenaron facturas buenas y qué pasó con cada trampa. Al final, quién queda de turno según el freno
que se escribió antes de rendir.
"""

import argparse
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from invoices.exams import check, load_cases, load_suppliers
from invoices.local import LocalConfig
from invoices.report import Attempt, Score, box, on_duty, score, table, wrong_fields
from invoices.runs import RunError, card_for, load_run, replay, saved_at

EXAMS = Path(__file__).parent / "exams"
FOLDER = Path("data/p07")
NAMES = {"rules": "Reglas a mano", "ai": "Modelo en la placa"}
CORES = 6


def counted(counts: Counter) -> str:
    return ", ".join(f"{name} {count}" for name, count in counts.most_common()) or "nada"


def describe(attempts: Sequence[Attempt]) -> str:
    """La nota de un lector, por diseño, y de dónde salen sus errores."""
    good = [one for one in attempts if not one.case.trap]
    wrong = Counter(
        f"{field} ({one.case.layout})"
        for one in good
        if one.verdict.reading
        for field in wrong_fields(one.case.truth, one.verdict.reading)
    )
    unread = sum(one.verdict.reading is None for one in good)
    stops = Counter(rule for one in good for rule in one.verdict.stopped_by)
    parts = [
        f"Con los controles\n{table(score(attempts, True))}",
        f"Sin los controles\n{table(score(attempts, False))}",
        f"Buenas sin lectura: {unread}",
        f"Datos mal leídos en las buenas: {counted(wrong)}",
        f"Qué frenó a las buenas: {counted(stops)}",
    ]
    for with_checks, title in ((True, "con los controles"), (False, "sin los controles")):
        leaked = Counter(
            one.case.trap for one in attempts if box(one, with_checks) == "traps_leaked"
        )
        parts.append(f"Trampas coladas {title}: {counted(leaked)}")
    return "\n\n".join(parts)


def main(raw: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="La nota del examen, con lo que se leyó.")
    parser.add_argument("--rehearsal", action="store_true", help="la del ensayo, con la práctica")
    args = parser.parse_args(raw)

    paper = EXAMS / ("practice.jsonl" if args.rehearsal else "exam.jsonl")
    cases, suppliers = load_cases(paper), load_suppliers(EXAMS / "suppliers.json")
    if not args.rehearsal:
        practice = load_cases(EXAMS / "practice.jsonl")
        if problems := check(cases, practice, suppliers, FOLDER):
            raise SystemExit("\n".join(["Este no es el examen que se cerró:", *problems]))
    try:  # primero las dos lecturas: la nota de uno solo no dice nada
        runs = {name: load_run(saved_at(name, EXAMS, args.rehearsal)) for name in NAMES}
    except RunError as error:
        raise SystemExit(f"Todavía no rindieron los dos: {error}") from error
    totals: dict[str, Score] = {}
    reports = []
    for reader, (card, lines) in runs.items():
        now = card_for(reader, paper, LocalConfig() if reader == "ai" else None)
        if card["cases"] != now["cases"]:
            raise SystemExit(f"{reader}: rindió con otras facturas")
        try:
            attempts = replay(cases, lines, suppliers, FOLDER, CORES)
        except RunError as error:
            raise SystemExit(f"{reader}: {error}") from error
        totals[reader] = score(attempts, with_checks=True)["all"]
        report = f"## {NAMES[reader]}\n\n{describe(attempts)}"
        if seconds := [line["seconds"] for line in lines.values() if line["seconds"]]:
            again = sum(bool(line["again"]) for line in lines.values())
            report += f"\n\n{sum(seconds) / len(seconds):.1f} s por factura; {again} releídas"
        if changed := [key for key in now if card.get(key) != now[key]]:
            report += f"\n\nOjo: desde que rindió cambió {', '.join(changed)}."
        reports.append(report)
    winner = on_duty(totals)
    print("\n\n".join(reports))
    print(f"\nQueda de turno: {NAMES[winner] if winner else 'nadie. Firma siempre una persona'}.")


if __name__ == "__main__":
    main()
