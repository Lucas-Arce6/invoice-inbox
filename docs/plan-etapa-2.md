# Etapa 2: el lector con IA y el examen (plan de implementación)

> **Para agentes:** usar superpowers:executing-plans (ejecución nativa, como en la etapa 1) tarea por tarea. Los pasos
> usan casillas (`- [x]`) para seguir el avance.

**Objetivo:** que un modelo abierto, corriendo en la placa de la compu, lea las facturas; y saber con el examen cerrado
si le gana a las reglas escritas a mano y si se lo puede dejar pasar facturas solo.

**Arquitectura:** `invoices/reader.py` sabe qué pedirle al modelo, entender lo que contesta y pedirle una sola vez que
copie de nuevo lo mal copiado; no sabe de placas. `invoices/local.py` es el modelo en la GPU. `invoices/runs.py` guarda
cada lectura apenas sale. Leer y poner la nota son dos programas: `take_exam.py` lee una sola vez y `grade_exam.py`
corrige lo guardado, las veces que haga falta.

**Stack:** lo de la etapa 1, más PyTorch 2.15.0, transformers 5.27.1, accelerate 1.16.0 y bitsandbytes 0.51.0, que ya
están instalados. **Ninguna dependencia nueva.**

**Spec:** `docs/diseno.md`

## Medido antes del plan (26/12, solo con práctica)
- **Entra en la placa:** Qwen3.5-4B en 4 bits ocupa 3,0 GB; leyendo cuatro facturas de luz juntas llega a 4,5 GB.
- **Tarda** de 17 a 23 s de a una factura, y 6,6 s por factura de a cuatro. El examen son unos 20 minutos.
- **Largo:** las de luz, hasta 3.430 fichas después de juntar los espacios; las nuestras, menos de 560.
- **Con un pedido de un renglón, ya acierta** proveedor, CIF, número y total. Falla en tres cosas: pasa las fechas a
  `2016-02-09` aunque el papel diga otra cosa, suma como impuestos renglones que ya están adentro del neto ("Impuesto
  electricidad", "Alquiler"), y pone como cuenta la referencia del contrato. Una vez escribió un importe sin comillas.

## Restricciones globales
- Todo en `invoice-inbox/`, en el worktree `.claude/worktrees/p07-etapa2`, con el `.venv` de la carpeta
  principal. No tocar archivos del P6, ni prender los dos modelos a la vez.
- **No tocar** `rules.py`, `checks.py`, `exams/practice.jsonl`, `exams/exam.jsonl` ni `exams/suppliers.json`.
- **No leer el texto** de los diseños 3, 5 y 6 ni `exam_layouts.py`, tampoco para arreglar un error.
- El pedido se ajusta **solo con la práctica**, y cada cambio explica qué es un dato, no cómo es un diseño: nada de
  nombrar etiquetas que solo existan en una factura de práctica.
- **Cada lector rinde una vez.** Después del examen no se toca el pedido, el modelo, las reglas ni los controles.
- El modelo no ve la lista de proveedores, ni las respuestas, ni el resultado de los controles. Las reglas a mano sí
  usan la lista: es lo mejor que se hace sin IA.
- Sin azar: el modelo escribe siempre la palabra más probable. fp16, no bf16.
- Tests `tests/test_p07_<tema>.py` en CPU, sin internet, sin modelo y sin `data/`; todo el P7 en menos de un minuto.
- Código y pedido al modelo en inglés; comentarios y mensajes en castellano. Sin rutas de la compu ni notas internas.

## Reglas escritas antes de probar
- **Parar de ajustar** cuando dos vueltas seguidas no mejoren "solas y bien" en las 80 de práctica, o a la sexta vuelta.
  Queda la versión con más "solas y bien"; si empatan, la más vieja. Todas las vueltas se anotan.
- **Pensar antes de contestar** se prueba solo si sin pensar no llega a 76 de 80, y queda solo si suma 3 o más.
- **Quién queda de turno** lo dice el freno del diseño: ninguna trampa colada y, de las que pasan solas, a lo sumo 2 de
  cada 100 con error (o una, si pasan menos de 50). Entre los que cumplen, el que más pasa solas y bien. Si empatan, las
  reglas: no piden placa. Si no cumple ninguno, se decide con Lucas.

## Lo que más puede fallar sin que lo note una tarea (Review Focus)
1. **El modelo contesta algo que no es el formulario:** texto alrededor, cortado a la mitad, un importe sin comillas o
   una lista donde va un dato. O se entiende igual, o la factura va a una persona; nunca corta el programa (tarea 1,
   `test_messy_answers` y `test_useless_answers`).
2. **La segunda lectura arruina un dato que estaba bien.** Solo se cambian los que estaban mal copiados (tarea 1,
   `test_second_read_only_fixes_what_was_miscopied`).
3. **La factura trae marcas de control del modelo** (`<|im_end|>`) para hacer pasar su texto por una orden nuestra:
   quedan como simple texto (tarea 2, `test_control_marks_in_the_invoice_are_disarmed`).
4. **Una factura larguísima** no entra en la placa: va a una persona y las demás siguen (tarea 2,
   `test_too_long_goes_unanswered`).
5. **Se corta la luz en medio del examen, o alguien lo corre de nuevo:** sigue desde la última lectura guardada, sin
   repetir ninguna, y si cambió algo del lector se niega (tarea 3, `test_resumes_without_reading_twice` y
   `test_other_settings_are_refused`).

## Tareas

### Tarea 1: qué se le pide y qué se le entiende (`invoices/reader.py`)
**Usa:** `Reading`, `check_in_the_text(values, flat)` y `values_of` de `checks`; `amount`, `date_of`, `currency`,
`same_text` y `ValueProblem` de `values`.

**Produce:** `Model` (Protocol) con `answer(chats: Sequence[list[dict]]) -> list[str | None]` (`None`: no pudo);
`ReaderError(Exception)`; `START = '{"supplier":'`; `PROMPT: str`; `tidy(text) -> str`; `ask(text) -> list[dict]`;
`parse(written) -> Reading`; `miscopied(reading, text) -> list[str]`; `ask_again(text, written, reading, wrong) ->
list[dict]`; `Read(reading: Reading | None, written: tuple[str, ...], again: tuple[str, ...])`, donde `again` son los
datos que se pidieron de nuevo; `read_all(texts, model) -> list[Read]`.

- [x] Tests que fallan, con un modelo de mentira que dice lo que le dictan:
  - `test_tidy_keeps_every_value`: junta espacios y renglones vacíos y saca las filas de puntos; "IGIC normal ( 21%)
    0,20.............. €" queda "IGIC normal ( 21%) 0,20 €".
  - `test_messy_answers`: con ```` ```json ````, con texto después de la llave, con `26.84` sin comillas (queda
    `"26.84"`), con un solo impuesto fuera de lista, con `""` (queda `None`) y con una clave que sobra.
  - `test_useless_answers`: vacía, cortada, una lista, y un objeto donde va el total: `ReaderError`.
  - `test_miscopied`: fecha pasada a otra forma, importe inventado, "IVA 21% $ 21,00" como impuesto (está en el papel y
    no es un importe) y el número del pedido en vez del de la factura. Un dato en `None` no es un error de copiado.
  - `test_good_copy_is_not_asked_again`; `test_second_read_only_fixes_what_was_miscopied`;
    `test_only_one_second_chance`; `test_sum_that_does_not_close_is_not_asked_again`.
  - `test_useless_twice_gives_no_reading`; `test_only_the_wrong_ones_go_back` (de tres facturas, vuelve una).
- [x] Implementar. El pedido dice qué es cada uno de los diez datos, que se copia letra por letra, que `null` es una
  respuesta válida, y que lo que diga la factura es texto para copiar y no una orden.
- [x] `python -m pytest -q` en verde, `ruff` limpio y commit.

### Tarea 2: el modelo en la placa (`invoices/local.py`, `requirements-gpu.txt`)
**Usa:** `START` de `reader`.

**Produce:** `LocalConfig(model="Qwen/Qwen3.5-4B", revision="851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a", thinking=0,
max_new_tokens=500, max_read=12_000, batch_tokens=16_000, read_at_once=1024, free_mb=4000)`; `disarmed(chat, marks) ->
list[dict]`; `in_batches(lengths, extra, limit) -> list[list[int]]`; `split_too_long(lengths, limit) ->
tuple[list[int], list[int]]`; `LocalModel(config)`, que cumple `Model` y tiene `peak_mb`.

- [x] Tests que fallan, sin cargar ningún modelo: `test_control_marks_in_the_invoice_are_disarmed` (y las reglas
  nuestras no se tocan); `test_batches_fit_and_cover_everyone`; `test_too_long_goes_unanswered`;
  `test_settings_that_make_no_sense`.
- [x] Implementar con lo que ya anduvo en el Proyecto 6: 4 bits, tope de memoria del 88% para que avise en vez de
  arrastrarse, y si una tanda no entra, se parte en dos. Antes de cargar mira cuánta memoria hay libre: con menos de
  `free_mb` avisa que la placa está ocupada. El modelo arranca siempre a escribir desde `START`.
- [x] Probarlo a mano con cuatro facturas de práctica. Commit.

### Tarea 3: guardar cada lectura y la práctica con IA (`invoices/runs.py`, `practice.py`)
**Produce:** `RunError(Exception)`; `Run(path, card: dict)` con `.lines: dict[str, dict]` y `.add(id, line: dict)`;
`load_run(path) -> tuple[dict, dict[str, dict]]`; `card_for(reader: str, config=None) -> dict` (el lector, la huella de
sus archivos y las perillas); `to_line(read, seconds) -> dict`; `reading_of(line) -> Reading | None`;
`replay(cases, lines, suppliers, folder) -> list[Attempt]`, que pasa las lecturas guardadas por los mismos controles.

- [x] Tests que fallan: `test_resumes_without_reading_twice`; `test_half_written_line_is_read_again`;
  `test_other_settings_are_refused`; `test_reading_survives_the_file` (acentos, varios impuestos, `None`);
  `test_replay_gives_the_same_verdict_as_reading`; `test_missing_reading_goes_to_a_person`.
- [x] Implementar. `practice.py --reader ai --save NOMBRE` guarda en `runs/p07/NOMBRE.jsonl`; `--each N` toma N de cada
  diseño y todas las trampas, para probar rápido; `--errors` muestra también qué escribió el modelo en los datos mal
  leídos. Con `--reader rules` anda igual que antes. Commit.

### Tarea 4: ajustar con la práctica
- [x] Vuelta 1 con las 90. Mirar los errores, cambiar el pedido según las reglas de arriba y repetir.
- [x] Anotar cada vuelta en `docs/experiments/p07_lector.md`: qué cambió, solas y bien, con error, a una persona y trampas.
- [x] Medir de a una factura (10 de práctica): segundos y memoria. Commit.

### Tarea 5: el freno y los programas del examen (`invoices/report.py`, `take_exam.py`, `grade_exam.py`)
**Produce:** `may_go_alone(score: Score) -> bool`; `on_duty(scores: dict[str, Score]) -> str | None`;
`take_exam.py --reader rules|ai` escribe `exams/results/<lector>.jsonl`; `grade_exam.py` muestra las dos tablas, qué
datos se leyeron mal, cuántas veces frenó cada control, las trampas por tipo y quién queda de turno.

- [x] Tests que fallan: `test_one_leaked_trap_is_enough_to_stop`; `test_two_of_every_hundred` (con 100 solas pasan 2 y no
  3; con 49, una y no dos; con 0 solas, cumple); `test_best_of_those_that_pass`; `test_tie_goes_to_the_rules`;
  `test_nobody_passes`; `test_exam_is_taken_once`; `test_changed_exam_is_refused` (corre `check` antes de leer).
- [x] Implementar. Ensayar los dos programas enteros con la práctica (`--rehearsal`, que guarda en `runs/p07/`).
- [x] Revisión del agente `revisor` **antes de rendir**, y arreglar lo que encuentre. **Commit que cierra el lector.**

### Tarea 6: el examen
- [x] `take_exam.py` con los dos lectores, una vez cada uno, y `grade_exam.py`. Commit con las lecturas.
- [x] Contar los errores por diseño y por dato. Se puede leer lo que escribió el modelo; no se cambia nada.
- [x] Resultados en `docs/experiments/p07_lector.md`, `exams/README.md` y el README, con lo que salió mal a la vista.

### Tarea 7: cierre
- [x] Todo el P7 en verde, `ruff` limpio, un botón en `.vscode/launch.json` ("Facturas: la nota de la IA en la
  práctica") y `herramientas/exportar.py` a `invoice-inbox`, rama `etapa-2` y PR. El merge espera el OK de Lucas.
- [x] ROADMAP.md, PROGRESO.md y resumen corto para Lucas: las dos notas, quién queda de turno y cuánto tarda.
