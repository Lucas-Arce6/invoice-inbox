# invoice-inbox

**Work in progress.** An invoice arrives by email, an AI model reads it, plain code checks every number, a person signs,
and it ends up as a draft in the accounting program. Everything runs on one computer, with free software and no
accounts. The invoices are test documents: none of them is real.

*[Resumen en español más abajo](#resumen-en-español).*

| Stage | | |
|---|---|---|
| 1 | The invoices, the nine checks, and the exam, closed | **done** |
| 2 | The reader: an open model on a 6 GB gaming GPU, and its exam | **done** |
| 3 | The whole circuit: email, n8n, SQL and an accounting program | **done** |
| 4 | The review page, and its recorded demo | **done** |
| 5 | Release: public demo | next |

## The review page

![An invoice on the page: the list on the left, the paper in the middle with the three amounts that do not add up circled in red, and the form on the right saying that the sum does not close](docs/page.png)

The paper is in the middle, because it is what counts. On its right, what the AI copied from it.

- **Every value points at the paper.** Click one, and the page marks where it is written. What did not pass a check is
  circled in red, like with a pencil.
- **Each doubt is ticked on its own.** There is no button to accept everything. A tick is for the reason that was read:
  if the value or the reason changes, even while the page is open, it has to be ticked again.
- **It looks for hidden text.** The one trap that fooled the AI in [its exam](#the-exam) was text that nobody can see.
  The page draws the PDF and looks at the pixels where each value is supposed to be: there have to be about as many
  strokes as letters, and no other text on the same spot. [Fourteen tricks](web/src/find.test.ts) are in the tests, from
  white letters to a date written over another one. What it cannot tell is hidden text on top of a picture: that would
  need a program that reads images.
- **Two people at once.** If somebody else signs or rejects first, the page shows who, and what you had typed.
- **The page decides nothing.** It asks the API, which checks everything again when somebody signs.

There is a [recorded demo](record_demo.py) of it that needs no server: the same page, with the answers that the API gave
to 18 invented invoices. To see it on your computer, with Node 26:

```bash
cd web
npm ci
npm run build:demo
python -m http.server 8072 --bind 127.0.0.1 --directory dist-demo     # then open http://127.0.0.1:8072
```

## The circuit

```mermaid
flowchart LR
    mail[Mailbox] -->|every PDF| n8n
    n8n -->|PDF| api[Our API: reads and checks]
    api <--> db[(PostgreSQL)]
    api -->|what is wrong with it| n8n
    n8n -->|notice with a link| office[The office's email]
    person([A person]) -->|corrects and signs| api
    api -->|signed| n8n
    n8n -->|draft, only once| erp[Dolibarr]
```

- **[n8n](https://n8n.io) moves things, our code decides.** The [four flows](flows) carry PDFs, emails and drafts from one
  program to the next. What an invoice says, whether it can go on and who signed it lives in Python and SQL, with tests.
- **A person always signs.** The circuit has no setting to skip it: the reader did not pass [its exam](#the-exam).
- **Only drafts.** n8n's key for [Dolibarr](https://www.dolibarr.org) could also confirm and pay invoices, because its
  permissions are not that fine. So a [gate in front of it](circuit/dolibarr/only-drafts.conf) only lets it look for
  and create suppliers and drafts.
- **Every step can be repeated.** The same email twice is one case. Before creating a draft, the flow looks for it; after
  creating it, the API compares what Dolibarr saved with what was signed.

### Start it

It needs Docker, about 4 GB of memory, and Python 3.13. From this folder:

```bash
pip install -r requirements.txt
python make_keys.py      # random passwords, in a file that never leaves your computer
docker compose up -d --build --wait     # three minutes the first time; the flows load half a minute later
```

Send an invoice and read the notice it causes:

```bash
python postbox.py send samples/invoice-01.pdf
python postbox.py read
```

The notice brings a link: open it, look at the invoice and sign it. The draft is in Dolibarr a few seconds later. The
same can be done from the terminal, with `inbox.py show 1` and `inbox.py approve 1 --by Ana`. [`samples/`](samples) has eight good invoices and nine traps to try.

| | Where | Who |
|---|---|---|
| The flows, in n8n | [localhost:5678](http://localhost:5678) | `office@desk.test`, with `N8N_PASSWORD` from `.env` |
| The drafts, in Dolibarr | [localhost:8071](http://localhost:8071) | `admin`, with `ERP_PASSWORD` from `.env` |
| The inbox | [127.0.0.1:8070](http://127.0.0.1:8070) | |

Everything listens on this computer only. `docker compose down` turns it off and keeps the data; with `-v` it also
deletes it.

This way there is no GPU involved: the model's answers for the sample invoices were recorded once, and any other
invoice gets an empty form. `READER=rules docker compose up -d` uses the hand-written rules instead. With an NVIDIA GPU
of 6 GB, the model reads whatever arrives:

```bash
pip install -r requirements-gpu.txt --extra-index-url https://download.pytorch.org/whl/cu132
docker compose down
docker compose -f compose.yaml -f compose.gpu.yaml up -d --wait
npm --prefix web ci
npm --prefix web run build      # the page, once
python serve.py --reader ai
```

This last way was tried with Docker Desktop on Windows. The sample invoices are from December 2026, so the circuit
believes that it is that month: set `TODAY=` (empty) to use today's date with invoices of your own.

### What happens when something breaks

[`try_circuit.py`](try_circuit.py) checks this with real emails, turning programs off on purpose:

| What breaks | What happens |
|---|---|
| Our API is down | n8n tries five times, then emails the office with a link to try again. The other PDFs go on |
| n8n dies with an invoice in its hands | When it comes back it reports the one it dropped, and *Retry* brings it in |
| Dolibarr is down when somebody signs | The signature stays. The daily reminder loads it, once, even if four reminders run together |
| n8n is down when somebody signs | It is written down in the case, and the next reminder loads it |
| The database or the mailbox restarts | Everybody reconnects by themselves |
| n8n loses an email without noticing | Once a day the API compares the mailbox with what came in, takes what is missing and says so |
| The same email arrives twice | One case, one notice |
| The same invoice arrives in another email | A second case that can only be rejected |
| An email comes without a PDF | The office hears about it |

After changing a flow in n8n, `export_flows.py` brings it back to [`flows/`](flows), without the keys.

## The reader

A reader copies ten values from the invoice, exactly as printed. Then nine checks, plain code with no AI, decide
whether it can go through alone: it is one invoice, nothing is missing, every value is really on the paper, the sum
closes, the dates make sense, the supplier is on the list, it did not arrive before, the bank account is the usual
one, and it is under the amount that a person must sign. One check that does not pass, and the notice says which.

There are two readers: a set of hand-written rules, and an open language model (Qwen3.5-4B, squeezed to 4 bits) that
runs on a 6 GB gaming GPU at about 7 seconds per invoice in groups of four, or 20 one at a time, as in the circuit. No invoice leaves the computer and nothing is paid per page.

### The exam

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

### Measure it again

Python 3.13. The first command downloads 180 public invoices, about three files each: they come out of a 31 GB zip
without downloading it.

```bash
python get_data.py
python make_samples.py practice
python practice.py --reader rules --errors
python -m pytest -q
```

With the GPU, the same for the model. The first run downloads it.

```bash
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
**En construcción.** Llega una factura por mail, un modelo de IA la lee, código común controla cada número, una persona
firma y queda cargada como borrador en el programa de gestión. Corre todo en una sola compu, con programas gratuitos y
sin cuentas en ningún lado. Las facturas son de prueba: ninguna es real.

- **El circuito (etapa 3):** correo, cuatro flujos de n8n, una API en Python con PostgreSQL y Dolibarr. n8n lleva las
  cosas de un lado a otro; las decisiones están en el código, con tests. A Dolibarr solo se le pueden pedir borradores:
  confirmar y pagar está cerrado.
- **Si algo se cae, ninguna factura se pierde ni se carga dos veces:** se probó apagando los programas a propósito, con
  mails de verdad.
- **El examen (etapa 2):** con 150 facturas buenas y 30 trampas de diseños nuevos, la IA hizo solas y bien 46 y no anotó
  ninguna mal; las reglas a mano, 8, con 31 mal anotadas. A la IA se le coló una trampa, y la regla escrita antes era
  ninguna: por eso la IA completa el formulario y firma siempre una persona.
- **La página (etapa 4):** muestra el papel al lado de lo que leyó la IA, marca dónde está escrito cada dato y rodea con rojo
  lo que hay que mirar. También mira si donde dice estar un dato se ve algo, porque la trampa que se coló era un texto
  escondido. Hay una demo grabada que anda sin servidor.
- **Sigue (etapa 5):** publicarla.
