"""Le toma la práctica a un lector y muestra la nota, con los controles y sin ellos.

    python practice.py --reader rules
    python practice.py --reader rules --errors   # y qué falló en cada una
    python practice.py --reader ai --save vuelta-1 --errors

La práctica se puede repetir las veces que haga falta: con ella se ajustan los lectores. El examen es
otro, está cerrado y cada lector lo rinde una sola vez. La IA pide una placa NVIDIA con 6 GB, y lo
que lee queda guardado en `runs/p07/` con el nombre que se le ponga.
"""

import argparse
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from invoices.checks import values_of
from invoices.exams import Case, load_cases, load_suppliers
from invoices.local import GpuFull, LocalConfig
from invoices.report import Attempt, box, score, table, wrong_fields
from invoices.runs import Run, RunError, card_for, open_reader, replay, take

EXAMS = Path(__file__).parent / "exams"
FOLDER = Path("data/p07")
RUNS = Path("runs/p07")
CORES = 6


def some(cases: Sequence[Case], each: int | None) -> list[Case]:
    """Las primeras de cada diseño y todas las trampas: para probar rápido un cambio."""
    counted: Counter = Counter()
    chosen = []
    for case in cases:
        counted[case.layout] += not case.trap
        if case.trap or each is None or counted[case.layout] <= each:
            chosen.append(case)
    return chosen


def explain(one: Attempt) -> str:
    """Un renglón por factura que no pasó sola y bien, y otro por cada dato mal leído."""
    case, verdict = one
    parts = [case.id]
    if verdict.stopped_by:
        parts.append(f"la frenó: {', '.join(verdict.stopped_by)}")
    if verdict.reading is None:
        return " · ".join([*parts, "no se leyó"])
    said = values_of(verdict.reading)
    wrong = [
        f"\n      {name}: leyó {said.get(name)} y es {getattr(case.truth, name)}"
        for name in wrong_fields(case.truth, verdict.reading)
    ]
    return " · ".join(parts) + "".join(wrong)


def show(attempts: Sequence[Attempt], errors: bool) -> None:
    for with_checks, title in ((True, "Con los controles"), (False, "Sin los controles")):
        print(f"\n{title}\n{table(score(attempts, with_checks))}")
    good = [one for one in attempts if not one.case.trap]
    stops = Counter(rule for one in good for rule in one.verdict.stopped_by)
    if stops:
        named = ", ".join(f"{rule} {count}" for rule, count in stops.most_common())
        print(f"\nQué frenó a las buenas: {named}")
    if errors:
        for one in attempts:
            if box(one, with_checks=True) not in ("alone_ok", "traps_stopped"):
                print("  " + explain(one))


def main() -> None:
    parser = argparse.ArgumentParser(description="La nota de un lector en la práctica.")
    parser.add_argument("--reader", choices=("rules", "ai"), default="rules")
    parser.add_argument("--errors", action="store_true", help="muestra qué falló en cada factura")
    parser.add_argument("--save", help="nombre para guardar las lecturas (la IA lo necesita)")
    parser.add_argument("--each", type=int, help="solo las primeras N de cada diseño")
    parser.add_argument("--at-once", type=int, default=8, help="cuántas facturas se leen juntas")
    parser.add_argument(
        "--thinking",
        type=int,
        help="fichas que la IA puede pensar antes de contestar (0: no piensa)",
    )
    args = parser.parse_args()
    if args.reader == "ai" and not args.save:
        parser.error("la IA tarda unos minutos: ponele un nombre con --save, así queda guardado")

    cases = some(load_cases(EXAMS / "practice.jsonl"), args.each)
    if missing := [case.file for case in cases if not (FOLDER / case.file).exists()]:
        raise SystemExit(
            f"Faltan {len(missing)} facturas: corré get_data.py y make_samples.py (están fuera de git)."
        )
    suppliers = load_suppliers(EXAMS / "suppliers.json")
    config = LocalConfig() if args.reader == "ai" else None
    if config and args.thinking is not None:
        config = replace(config, thinking=args.thinking)
    path = RUNS / f"{args.save or 'reglas'}.jsonl"
    if not args.save:
        path.unlink(missing_ok=True)  # las reglas tardan segundos: siempre leen de nuevo
    try:
        run = Run(path, card_for(args.reader, EXAMS / "practice.jsonl", config))
        if any(case.id not in run.lines for case in cases):
            reader = open_reader(args.reader, suppliers, config)
            take(cases, reader, run, FOLDER, args.at_once, CORES, tell=progress)
        attempts = replay(cases, run.lines, suppliers, FOLDER, CORES)
    except (RunError, GpuFull) as error:
        raise SystemExit(str(error)) from error
    show(attempts, args.errors)
    seconds = [line["seconds"] for line in run.lines.values() if line["seconds"]]
    if args.reader == "ai" and seconds:
        again = sum(bool(line["again"]) for line in run.lines.values())
        print(f"\n{sum(seconds) / len(seconds):.1f} s por factura; {again} con segunda vuelta.")


def progress(done: int, total: int) -> None:
    print(f"  {done} de {total}", flush=True)


if __name__ == "__main__":
    main()
