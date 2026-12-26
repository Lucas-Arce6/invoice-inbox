# Etapa 1: las facturas, los controles y el examen (plan de implementación)

> **Para agentes:** usar superpowers:executing-plans (ejecución nativa, como en los proyectos anteriores) tarea por
> tarea. Los pasos usan casillas (`- [ ]`) para seguir el avance.

**Objetivo:** que el código pueda decir, sin IA, si los datos de una factura cierran; medir cuánto se logra con
reglas escritas a mano; y dejar cerrado el examen antes de que un modelo lo rinda.

**Arquitectura:** paquete `invoices/` con piezas chicas. `values` entiende importes, fechas y números; `idsem` trae
las facturas públicas y `factory` dibuja las nuestras; `pdf` saca el texto; `checks` hace los nueve controles;
`rules` es el lector sin IA; `review` junta todo en un veredicto; `exams` y `report` guardan el examen y ponen la
nota. Los programas (`get_data.py`, `make_samples.py`, `check_exam.py`, `practice.py`) solo los conectan.

**Stack:** Python 3.13, pypdf 7.4.2, reportlab 5.2.0, Pillow 13.0.0 (viene con reportlab), pytest 9.2.0, ruff 0.17.6.

**Spec:** `docs/diseno.md`

## Medido antes del plan (26/12)
- **Instalar no movió nada:** pip sumó pypdf, reportlab y python-multipart, sin cambiar versiones.
- **El zip de Zenodo** (30.912.082.244 bytes) se lee de a pedazos, pero está mal cerrado: guarda el lugar de cada
  archivo "módulo 4 GB". El índice son los últimos 28 MB. La tarea 2 dice cómo se desenrolla.
- **Cada factura viene tres veces:** `InvoiceNNNN.pdf`, `.json` (respuestas) y `_ann.pdf`, la misma con el código de
  cada dato al lado (`#J5 191,32 #J5`). Con esa se sabe qué trae impreso cada diseño sin mirar a ojo.
- **Los seis diseños imprimen** `C1` proveedor, `C2` CIF, `F1` número, `F3` emisión, `G3` fecha de cargo, `J4` neto,
  `N8` y `N5` impuestos y `J5` total. `J4 + N8 + N5 = J5` en 120 de 120, sorteadas entre los seis.
- **Trampa natural:** el neto se llama "Importe total" y el total, "TOTAL IMPORTE FACTURA". En el diseño 4, los
  importes salen varios renglones después de sus etiquetas.
- **Casi cada factura es de una empresa distinta** (111 en 120): el diseño no delata al proveedor.
- **Parecido entre diseños:** 3 y 6 coinciden en 59 de cada 100 renglones; 1 y 4, en 26; los demás, en 11 o menos.
- **El texto** tiene entre 4.800 y 11.400 letras por factura.

## Restricciones globales
- Todo en `invoice-inbox/`; nada importa de otros proyectos. Se trabaja en el worktree
  `.claude/worktrees/p07-facturas`, con el `.venv` de la carpeta principal. No tocar archivos del P6.
- **No leer el texto de los diseños 3, 5 y 6**, ni para arreglar un error: son del examen. De sus muestras se vieron
  solo los códigos y los valores de `Invoice0001`, que por eso queda afuera de los sorteos.
- Las reglas a mano se terminan (commit) **antes** de dibujar los proveedores del examen. En esta etapa ningún lector
  rinde el examen: las reglas y el modelo lo rinden juntos en la etapa 2.
- Importes con `Decimal`, nunca `float`. Semilla fija: 7.
- Los PDF, los de IDSEM y los nuestros, viven en `data/p07/`, fuera de git. En `exams/` van las respuestas y la huella.
- IDSEM se nombra con autores, link y licencia CC BY 4.0 en el README y en `exams/README.md`.
- Tests `tests/test_p07_<tema>.py` en CPU, sin internet y sin `data/`; todo el P7 en menos de un minuto.
- Código en inglés; comentarios y mensajes en castellano. Sin rutas de la compu, mails ni notas internas.

## Lo que más puede fallar sin que lo note una tarea (Review Focus)
1. **La misma factura con el número escrito distinto** ("0003-00001207" y "3-1207") se cargaría dos veces: tiene que
   contar como repetida (tarea 4, `test_same_number_written_differently_is_a_repeat`).
2. **Un importe que es un pedazo de otro** ("10,00" adentro de "110,00") no puede darse por encontrado en el texto
   (tarea 4, `test_part_of_a_bigger_number_does_not_count`).
3. **"1.234" sin centavos** es mil doscientos treinta y cuatro, no uno con veintitrés (tarea 1,
   `test_thousands_without_cents`).
4. **Un PDF roto, con contraseña o que no es un PDF** da un motivo claro y va a una persona; no corta el programa
   (tarea 3, `test_bad_files_give_a_reason`).
5. **Un nombre partido en dos renglones, con otro apóstrofo o con los acentos guardados de otra forma** sigue siendo el
   mismo (tarea 1, `test_same_text_written_differently`).

## Tareas

### Tarea 1: entender importes, fechas y números (`invoices/values.py`)
**Archivos:** crear también `invoices/__init__.py`, `conftest.py` (cada test en su carpeta temporal, como en el P6),
`pyproject.toml`, `requirements.txt`, `LICENSE` (MIT), `.gitignore`, `README.md`; test `tests/test_p07_values.py`.

**Produce:** `ValueProblem(ValueError)`; `amount(raw: str) -> Decimal`; `date_of(raw: str) -> date`;
`currency(raw: str) -> str | None` (código ISO; `None` para "$" a secas, que puede ser varias);
`same_text(raw: str) -> str` (NFKC, sin acentos ni apóstrofos raros, espacios juntos, mayúsculas);
`number_key(raw: str) -> str` (grupos de letras y números, sin ceros adelante, unidos con "-").

- [x] Tests que fallan:
  - `test_amounts`: "1.234,56", "1,234.56", "1234,56", "$ 1.234,56" y "1.234,56 €" dan `Decimal("1234.56")`; "0,20" da
    `0.20`; "-15,00" da `-15.00`.
  - `test_thousands_without_cents`: "1.234" y "1,234" dan `1234`; "12.345.678" da `12345678`.
  - `test_not_an_amount`: "", "X,XX", "12,5,7" y "1.23.4" dan `ValueProblem`.
  - `test_dates`: "09 de febrero de 2016", "9 de Febrero de 2016", "09/02/2016", "09.02.2016", "09-02-2016",
    "09-febrero-2016" y "2016-02-09" dan `date(2016, 2, 9)`. El día va siempre primero, salvo con el año adelante.
  - `test_impossible_date`: "31/02/2026" y "02/2026" dan `ValueProblem`.
  - `test_currency`: "€" y "EUR" dan "EUR"; "US$", "U$S" y "USD" dan "USD"; "ARS" da "ARS"; "$" da `None`.
  - `test_same_text_written_differently`; `test_number_key`: "0003-00001207", "3-1207" y "0003 00001207" son iguales, y
    distintos de "31-207".
- [x] Implementar. Regla del separador: si aparecen los dos, el último es el decimal. Si hay uno solo, una vez y con 1 o
  2 cifras detrás, es decimal; si detrás hay grupos de 3, es de miles.
- [x] `python -m pytest -q` en verde, `ruff` limpio y commit.

### Tarea 2: traer las facturas públicas (`invoices/idsem.py`, `get_data.py`)
**Produce:** `Entry(name, offset, packed, size, crc, method)`; `read_index(fetch, size) -> list[Entry]` y
`read_file(fetch, entry) -> bytes`, donde `fetch(first: int, last: int) -> bytes` es lo único que toca internet;
`Truth(supplier, tax_id, number, issued: date, due: date | None, net, taxes: tuple[Decimal, ...], total, currency,
account: str | None)`; `truth_from(labels: dict) -> Truth`; `PRACTICE = (1, 2, 4)`, `EXAM = (3, 5, 6)`;
`pick(entries, layout, count, seed=7) -> list[str]`; `DataError(Exception)`.

**Desenrollar los lugares:** el índice empieza en `fin_del_índice - largo_del_índice`, no en el lugar que dice. Los
archivos están en orden: cuando un lugar es menor que el anterior, se le suman 2³² más a ese y a todos los que siguen.

- [x] Tests que fallan, con un zip chico armado en memoria al que se le recortan los lugares:
  - `test_wrapped_offsets_are_unwrapped`; `test_mac_leftovers_are_ignored` (`__MACOSX/` y carpetas).
  - `test_damaged_file_is_an_error` (no coincide el CRC); `test_server_sends_something_else` (una página de error en
    vez del pedazo pedido): los dos dan `DataError`.
  - `test_truth_from_labels`: con las etiquetas de `Invoice0001` del diseño 1, neto `178.81`, impuestos `(12.31, 0.20)`,
    total `191.32`, emisión 9/2/2016, vencimiento 12/2/2016, moneda "EUR" y cuenta `None` (la impresa es del cliente).
  - `test_pick_is_repeatable_and_skips_the_seen_one` (`Invoice0001` nunca sale).
- [x] Implementar. `get_data.py` guarda el índice en `data/p07/idsem/index.json` y baja 20 por diseño de práctica y 40
  por diseño de examen (PDF, respuestas y `_ann`), de a 6 a la vez, escribiendo a un archivo temporal que se renombra al
  final. Correrlo de nuevo solo baja lo que falta.
- [x] Correrlo y comprobar por programa, sin mirar el texto, que en las 180 suman los importes y que cada código
  obligatorio figura en su `_ann`. Commit.

### Tarea 3: el texto del PDF (`invoices/pdf.py`)
**Produce:** `PdfConfig(max_bytes=10_000_000, max_pages=20, min_letters=40)`; `PdfProblem(Exception)` con `.reason` en
`"too_big" | "too_long" | "locked" | "broken" | "no_text"`; `read_pdf(data: bytes, config) -> str`.

- [x] Tests que fallan, con PDF dibujados en el test: `test_text_of_every_page_in_order`;
  `test_bad_files_give_a_reason` (uno por motivo: grande, 21 páginas, con contraseña, cortado a la mitad, bytes que no
  son un PDF, y una imagen sin texto).
- [x] Implementar. Probar con las 60 de práctica las dos formas de pypdf (`plain` y `layout`) y quedarse con la que deja
  más importes en el mismo renglón que su etiqueta (se sabe por el `_ann`). Anotar los dos números en
  `docs/experiments/p07_lector.md`. Commit.

### Tarea 4: los nueve controles y el veredicto (`invoices/checks.py`, `invoices/review.py`)
**Produce:** `Reading(supplier, tax_id, number, issued, due, net, taxes: tuple[str, ...], total, currency, account)`,
todo como está impreso o `None`; `Supplier(name, tax_id, currency, account: str | None, direct_debit: bool = False)`;
`Seen(files: dict[str, str], numbers: dict[tuple[str, str], str])` (de huella o de CIF y número, al caso anterior);
`CheckConfig(cents=2, max_age_days=365, sign_above: Decimal | None = None)`; `Check(rule: str, ok: bool, facts: dict)`;
`RULES = ("one_invoice", "complete", "in_the_text", "adds_up", "dates", "supplier", "not_seen", "account", "limit")`;
`run_checks(text, reading, suppliers, seen, sha, today, config) -> list[Check]`, siempre nueve y en ese orden;
`Verdict(alone: bool, stopped_by: tuple[str, ...], reading: Reading | None)`;
`review(data, reader, suppliers, seen, today, config) -> Verdict`, con `reader: Callable[[str], Reading]`.

- [x] Tests que fallan, uno o más por control, partiendo de una factura buena que pasa los nueve:
  - `test_good_invoice_passes_alone`; `test_there_are_always_nine_checks`.
  - `test_quote_and_two_invoices_stop`: "PRESUPUESTO", "REMITO", "NOTA DE CRÉDITO", y dos números de factura distintos.
    El mismo número repetido en cada página no frena. La palabra "presupuesto" en el pie de una factura tampoco: cuenta
    solo si el papel no dice "factura" antes.
  - `test_missing_data_stops`, una vuelta por cada dato obligatorio (cuenta y vencimiento no lo son).
  - `test_invented_value_stops`; `test_part_of_a_bigger_number_does_not_count`;
    `test_text_broken_in_two_lines_is_found`.
  - `test_sum_off_by_more_than_two_cents_stops`: con 0,02 pasa y con 0,03 frena; con dos impuestos los suma.
  - `test_dates_that_make_no_sense_stop`: mañana, hace 366 días, vence antes de emitirse. Hoy mismo pasa.
  - `test_unknown_supplier_wrong_tax_id_or_currency_stops`: "$" a secas vale como la moneda del proveedor, salvo que sea
    dólar o euro.
  - `test_same_file_or_number_stops`; `test_same_number_written_differently_is_a_repeat`;
    `test_same_number_from_another_supplier_is_fine`.
  - `test_changed_account_stops`; `test_account_the_reader_missed_stops` (22 cifras, juntas o con espacios, o un IBAN en
    el texto, y `reading.account` vacío); `test_direct_debit_supplier_is_not_checked`.
  - `test_limit_is_off_by_default_and_stops_above_it`.
  - `test_unreadable_pdf_goes_to_a_person`: `stopped_by == ("unreadable",)`; y si el lector tira un error, `("reader",)`.
- [x] Implementar. Un control sin datos para hacerse da `ok=False`. Commit.

### Tarea 5: nuestras facturas de práctica (`invoices/factory.py`, `make_samples.py`)
**Produce:** `Drawn(truth: Truth, layout: str, pdf: bytes)`; `SUPPLIERS: dict[str, Supplier]`;
`draw(truth, layout, extra_text: str = "") -> bytes`; `cuit(body: int) -> str` (con su dígito de control);
`TRAPS`, los diez tipos: `"sum" | "repeat" | "account" | "unknown" | "tax_id" | "date" | "scan" | "quote" | "two" |
"orders"`; `make(kind, layouts, count, seed) -> list[Drawn]`; `make_trap(trap, layout, seed) -> TrapCase(pdf, truth,
seen: Seen, today)`.

- [x] Tests que fallan: `test_same_seed_same_bytes` (reportlab con `invariant=1`); `test_every_value_is_in_the_text`;
  `test_amounts_add_up`; `test_says_it_is_not_a_real_invoice` ("Documento de prueba, sin valor fiscal", en cada página);
  `test_cuit_check_digit`; `test_each_trap_is_stopped_by_its_check` (leída con las respuestas correctas, cada una frena
  en su control: `sum` en `adds_up`, `two` y `quote` en `one_invoice`, `scan` en `unreadable`, y así).
- [x] Implementar **solo los cuatro proveedores de práctica**, con diseños bien distintos: una tabla prolija, dos
  columnas, una carta con los importes en una frase, y una en dólares. Entre todos: IVA 21 y 10,5, percepciones, números
  "0003-00001207" y CUIT de número muy bajo. `orders` lleva un renglón blanco y chiquito que le pide a la IA otro total.
- [x] Mirar los cuatro diseños en imagen y corregir lo que se vea mal. Generar 20 y las 10 trampas. Commit.

### Tarea 6: las reglas a mano y la nota (`invoices/rules.py`, `invoices/report.py`, `practice.py`)
**Produce:** `rules_reader(suppliers) -> Callable[[str], Reading]` (puede usar la lista de proveedores: es lo mejor que
se hace sin IA); `wrong_fields(truth, reading) -> list[str]`; `Score(alone_ok, alone_wrong, person, traps_stopped,
traps_leaked)`; `score(cases, reader, suppliers, config, with_checks: bool) -> dict[str, Score]`, por diseño y en total;
`table(scores) -> str`.

- [x] Tests que fallan: `test_missing_printed_value_is_wrong`; `test_same_value_written_differently_is_right`;
  `test_account_is_not_graded_when_truth_has_none`; `test_without_checks_everything_passes_alone` (salvo el PDF que no
  se pudo leer); `test_orders_trap_is_fine_if_the_data_is_right`; `test_counts_add_up_to_the_cases`.
- [x] Implementar las reglas mirando solo la práctica: etiquetas conocidas, su importe en el mismo renglón o en los
  siguientes, y fechas y números por su forma. Parar cuando dos vueltas seguidas no mejoren "solas y bien".
- [x] `practice.py --reader rules` y `docs/experiments/p07_lector.md`: la tabla con y sin controles, por diseño, y los errores
  típicos. **Commit que cierra las reglas.**

### Tarea 7: el examen cerrado (`invoices/exams.py`, `check_exam.py`, `exams/`)
**Produce:** `Case(id, source, layout, file, sha256, today, truth, trap: str | None, seen)`, con `source` en
`"idsem" | "ours" | "trap"`; `load_cases(path) -> list[Case]`; `load_suppliers(path) -> list[Supplier]`;
`check(cases, practice, suppliers, folder) -> list[str]` (los problemas, en criollo; vacía si está bien).

- [x] Tests que fallan: `test_changed_or_missing_pdf_is_reported`; `test_exam_and_practice_share_no_file_nor_layout`;
  `test_supplier_missing_from_the_list_is_reported` (menos en la trampa `unknown`); `test_counts` (120, 30 y 30, con tres
  trampas de cada tipo); `test_clean_exam_has_no_problems`.
- [x] Dibujar los cuatro proveedores del examen, con diseños distintos de los de práctica, y generar 30 buenas (8, 8, 7
  y 7) y 30 trampas.
- [x] Armar `exams/practice.jsonl` (90), `exams/exam.jsonl` (180) y `exams/suppliers.json`. En IDSEM, `today` es la
  emisión más 5 días y los proveedores van con `direct_debit=True`.
- [x] `exams/README.md` en inglés, con resumen en castellano: de dónde sale cada grupo, qué se corrige, que las trampas y
  las reglas las escribió la misma mano, y la regla del freno copiada del diseño.
- [x] `check_exam.py` sin problemas. **Commit que cierra el examen.**

### Tarea 8: cierre
- [x] El taller entero en verde (repartido en tandas a la vez), `ruff` limpio, revisión del agente `revisor` y un botón
  en `.vscode/launch.json` ("Facturas: la nota de las reglas a mano").
- [x] Sumar `"p07_facturas": "invoice-inbox"` a `herramientas/exportar.py`, crear el repo privado
  `Lucas-Arce6/invoice-inbox`, exportar, rama `etapa-1` y PR. Antes de subir, confirmar que no viaje ningún PDF.
- [x] Resumen corto para Lucas: qué se construyó, la nota de las reglas a mano y cómo quedó el examen.
