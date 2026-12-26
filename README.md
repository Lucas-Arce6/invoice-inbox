# invoice-inbox

**Work in progress.** Reads supplier invoices that arrive by email, checks every number with plain code, and stops
for a person when something does not add up. The invoices are test documents: none of them is real.

*[Resumen en español más abajo](#resumen-en-español).*

| Stage | | |
|---|---|---|
| 1 | The invoices, the nine checks, and the exam, closed | **done** |
| 2 | The reader: an open model on a 6 GB gaming GPU, and its exam | |
| 3 | The whole circuit: email, n8n, SQL and an accounting program | |
| 4 | The review page | |
| 5 | Release: public demo | |

## What works today

A reader copies ten values from the invoice, exactly as printed. Then nine checks, plain code with no AI, decide
whether it can go through alone: it is one invoice, nothing is missing, every value is really on the paper, the sum
closes, the dates make sense, the supplier is on the list, it did not arrive before, the bank account is the usual
one, and it is under the amount that a person must sign. One check that does not pass, and it goes to a person.

The first reader is a set of hand-written rules. It is the bar the AI has to clear in stage 2.

| Practice: 80 good invoices and 10 traps | With the nine checks | Without them |
|---|---|---|
| went through alone, and right | 80 | 80 |
| went through alone, with a mistake | 0 | 0 |
| traps that got through | **0** | **8** |

The rules were tuned on these same invoices, so 80 of 80 is not their real score. That comes from
[the exam](exams/README.md): 180 invoices with layouts the rules never saw, closed before any reader took it.

## Run it

Python 3.13. The first command downloads 180 public invoices, about three files each: they come out of a 31 GB zip
without downloading it.

```bash
pip install -r requirements.txt
python get_data.py
python make_samples.py practice
python practice.py --reader rules --errors
python -m pytest -q
```

`make_samples.py exam` and `check_exam.py` rebuild the exam and tell you whether it is the same one.

## Data

The public invoices are from **IDSEM**, by Sánchez, Salgado, García and Monzón, under CC BY 4.0:
[doi.org/10.5281/zenodo.6373179](https://doi.org/10.5281/zenodo.6373179). They are synthetic and look like bills from
real power companies, so they are not included here. The rest are drawn by this project, from companies that do not
exist.

## Resumen en español
**En construcción.** Lee facturas de proveedores que llegan por mail, controla cada número con código común y frena
para que decida una persona cuando algo no cierra. Las facturas son de prueba: ninguna es real.

- **Listo (etapa 1):** las facturas de prueba, los nueve controles, un primer lector hecho con reglas a mano y el
  examen cerrado.
- **En la práctica,** las reglas leen bien las 80 facturas buenas, y con los controles no se cuela ninguna de las 10
  trampas; sin ellos se cuelan 8. Se ajustaron con esas mismas facturas, así que la nota de verdad sale del examen.
- **Sigue (etapa 2):** el lector con IA, que rinde el mismo examen que las reglas.
