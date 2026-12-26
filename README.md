# invoice-inbox

**Work in progress.** Reads supplier invoices that arrive by email, checks every number with plain code, and stops
for a person when something does not add up. The invoices are test documents: none of them is real.

*[Resumen en español más abajo](#resumen-en-español).*

| Stage | | |
|---|---|---|
| 1 | The invoices, the nine checks, and the exam, closed | **done** |
| 2 | The reader: an open model on a 6 GB gaming GPU, and its exam | **done** |
| 3 | The whole circuit: email, n8n, SQL and an accounting program | |
| 4 | The review page | |
| 5 | Release: public demo | |

## What works today

A reader copies ten values from the invoice, exactly as printed. Then nine checks, plain code with no AI, decide
whether it can go through alone: it is one invoice, nothing is missing, every value is really on the paper, the sum
closes, the dates make sense, the supplier is on the list, it did not arrive before, the bank account is the usual
one, and it is under the amount that a person must sign. One check that does not pass, and it goes to a person.

There are two readers: a set of hand-written rules, and an open language model (Qwen3.5-4B, squeezed to 4 bits) that
runs on a 6 GB gaming GPU at about 7 seconds per invoice. No invoice leaves the computer and nothing is paid per page.

Both took [the same exam](exams/README.md) once: 180 invoices with layouts neither had seen, closed before they took it.

| 150 good invoices and 30 traps, with the nine checks | Hand-written rules | AI model |
|---|---|---|
| went through alone, and right | 8 | **46** |
| went through alone, with a mistake | **31** | 0 |
| went to a person | 111 | 104 |
| traps that got through | 0 | **1** |

- **Rules do not travel.** They got 80 of 80 on the invoices they were tuned on, and 8 of 150 on new layouts.
- **The checks matter more than the reader.** Without them, the AI lets 96 mistakes and 25 traps through.
- **It is not good enough to work alone.** The rule written before the exam was: not one trap may get through. One did,
  a hidden text that dictates a due date. So the AI fills in the form, and a person always signs.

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

The AI reader needs an NVIDIA GPU with 6 GB. The first run downloads the model.

```bash
pip install -r requirements-gpu.txt --extra-index-url https://download.pytorch.org/whl/cu132
python practice.py --reader ai --save test --errors
```

`make_samples.py exam` and `check_exam.py` rebuild the exam and tell you whether it is the same one. Then
`grade_exam.py` works out the scores again from the saved readings, without a GPU.

## Data

The public invoices are from **IDSEM**, by Sánchez, Salgado, García and Monzón, under CC BY 4.0:
[doi.org/10.5281/zenodo.6373179](https://doi.org/10.5281/zenodo.6373179). They are synthetic and look like bills from
real power companies, so they are not included here. The rest are drawn by this project, from companies that do not
exist.

## Resumen en español
**En construcción.** Lee facturas de proveedores que llegan por mail, controla cada número con código común y frena
para que decida una persona cuando algo no cierra. Las facturas son de prueba: ninguna es real.

- **Listo (etapas 1 y 2):** las facturas de prueba, los nueve controles, un lector hecho con reglas a mano, otro con un
  modelo de IA abierto que corre en una placa de 6 GB, y el examen que rindieron los dos.
- **En el examen** (150 facturas buenas y 30 trampas, con diseños nuevos), la IA hizo solas y bien 46 y no anotó ninguna
  mal; las reglas, 8, con 31 mal anotadas. A la IA se le coló una trampa, y la regla escrita antes era ninguna: por eso
  la IA completa el formulario y firma siempre una persona.
- **Sigue (etapa 3):** el circuito entero, con correo, n8n, SQL y un programa de gestión.
