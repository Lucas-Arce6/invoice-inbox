# Etapa 3: el circuito (plan de implementación)

> **Para agentes:** usar superpowers:executing-plans (ejecución nativa, como en las etapas 1 y 2) tarea por tarea. Los
> pasos usan casillas (`- [ ]`) para seguir el avance.

**Objetivo:** mandás un mail con una factura y el circuito la lee, la controla, espera la firma de una persona y la deja
como borrador en el programa de gestión. Si algo se cae o se repite, nadie carga dos veces y alguien se entera.

**Arquitectura:** n8n mueve las cosas y Python decide. `invoices/store.py` guarda, `invoices/desk.py` decide (recibir,
aprobar, rechazar, cargada), `invoices/erp.py` prepara lo que se carga y revisa lo que quedó, `invoices/app.py` es la
ventanilla. Los flujos de n8n son archivos en `flows/` y todo se levanta con `docker compose up`.

**Stack:** n8n 3.7.6, Postgres 18.7, GreenMail 2.1.19, Dolibarr 24.0.4 y MariaDB 11.8.10 en Docker; FastAPI 0.166.0,
SQLAlchemy 2.1.10, psycopg 3.3.11, httpx 0.29.0 y python-multipart 0.0.37. **Ninguna dependencia fuera del diseño.**

**Spec:** `docs/diseno.md`

## Medido antes del plan (26/12, con las piezas prendidas a mano)
- **n8n se arma sin registrarse:** el usuario sale de variables de entorno. Arranca en 11 s; importar y publicar los
  flujos, 17 s más. Hay que importar con n8n ya prendido: antes no tiene su clave de cifrado.
- **El bloque de correo** tiene que ir con `trackLastMessageId: false`; de fábrica ignora los mails de antes de prenderlo.
- **Los reintentos de n8n** son 5 como mucho, cada 5 s. Un corte más largo necesita que alguien relance.
- **Dolibarr** tarda de 2 a 4 minutos la primera vez y segundos después. Crea la factura con sus renglones en un solo
  pedido, y rechaza solo el mismo número del mismo proveedor.
- **Una moneda que Dolibarr no conoce la guarda como pesos, sin avisar.** Hay que revisar lo que quedó.
- **La clave limitada de Dolibarr igual puede validar y pagar facturas.** Hay que cerrarlo antes, en su servidor web.
- **Desde Docker se llega** a un programa que en Windows atiende solo en `127.0.0.1`.
- Memoria sin el modelo: menos de 1 GB entre todas las piezas.

## Restricciones globales
- Todo en `invoice-inbox/`, en este worktree. Tests `tests/test_p07_<tema>.py` en CPU, sin internet, sin Docker,
  todo el P7 en menos de un minuto. El circuito de verdad se prueba a pedido con `try_circuit.py`.
- **El examen no se toca ni se vuelve a rendir.** El arreglo del control del número se mide solo con práctica; la nota
  sigue siendo 46 de 150, aunque `grade_exam.py` dé otra cosa con el control nuevo.
- **Nadie pasa solo** (`let_alone=False`): la IA completa y una persona firma.
- US$ 0, sin cuentas en internet, y las facturas no salen de la compu. Todo atiende solo en `127.0.0.1`: API 8070,
  Dolibarr 8071, n8n 5678, correo 3025 y 3143. Postgres solo se abre (54320) en el modo con placa.
- Las claves van en `.env`, fuera de git, con `.env.example` vacío. Ninguna clave en los flujos, los registros ni el chat.
- Tope de 10 MB y 20 hojas por PDF. `max_body_size` de 26 MB: uno de más de 10 MB igual abre un caso y va a una persona.
- Nunca se valida ni se paga nada en Dolibarr: solo borradores.
- Código, API, mails y lo que ve quien visita el repo, en inglés; comentarios y mensajes de los programas, en castellano.

## Lo que más puede fallar sin que lo note una tarea (Review Focus)
1. **Dos repetidas se frenan entre sí** y ninguna se puede aprobar. Cuentan solo las que llegaron antes y no fueron
   rechazadas (tarea 3, `test_only_the_later_one_is_a_repeat`).
2. **Dos personas aprueban a la vez**, o la misma aprieta dos veces: gana una y la otra se entera (tarea 3,
   `test_second_decision_is_refused`).
3. **Dolibarr guarda otra cosa** (moneda, total o redondeo): no se da por cargada (tarea 4,
   `test_what_was_saved_must_match`).
4. **Python se corta leyendo:** el caso ya estaba anotado y se lee al volver a pedirlo o al arrancar (tarea 3,
   `test_an_unread_case_is_read_later`).
5. **Una página de internet abierta en la misma compu** le manda un pedido a la API haciéndose pasar por la persona: se
   rechaza (tarea 5, `test_other_sites_cannot_use_it`).

## Tareas

### Tarea 1: el control del número
**Archivos:** `invoices/checks.py` (`LABELLED`), `tests/test_p07_checks.py`.
La letra del tipo de factura se comía la primera del número: "FACTURA BN9408486219" quedaba "N9408486219".
- [x] `test_number_that_starts_with_letters`: "FACTURA BN9408486219", "FACTURA AB-1234567" y "FACTURA N° CE20260001" dan el
  número entero; "FACTURA A 0003-00001207", "FACTURA A0003-00001207" y "FACTURA B N° 12345678" siguen igual.
- [x] Arreglar `LABELLED`: la letra es el tipo solo si no sigue otra letra o cifra, o si sigue un `LOCAL_NUMBER`.
- [x] Medir en la práctica con lecturas ya guardadas: reglas 80 de 80; IA 64 solas y bien, 0 con error, 10 de 10 trampas.
  Si algo baja, se arregla el control y no la medición.
- [x] Anotarlo en `exams/README.md`, `docs/experiments/p07_lector.md` y el README. Commit.

### Tarea 2: leer el PDF aparte (`invoices/apart.py`)
**Produce:** `Pages(text: str, photos: tuple[int, ...])`; `read_apart(data: bytes, seconds: float = 30) -> Pages`, que
tira `PdfProblem` con los motivos de siempre más `"too_slow"`. Corre `python -m invoices.apart` en otro proceso y le pasa
el PDF por la entrada. `photos` son las hojas con imagen y sin texto. Más de 100.000 letras: `"too_long"`.
- [x] `test_same_text_as_reading_it_here`, `test_a_stuck_pdf_is_cut` (con `seconds=0.01`), `test_photo_pages_are_named`,
  `test_reasons_travel` (roto, con clave, sin texto, larguísimo). Implementar. Commit.

### Tarea 3: la base y las decisiones (`invoices/store.py`, `invoices/desk.py`)
**Tablas:** `files` (huella, PDF), `suppliers`, `invoices` (mail, huella, estado, texto, hojas con foto, llegada, clave de
proveedor y número, valores finales en `Numeric(18, 2)`, número en Dolibarr), `readings` (versiones; quién y qué lector),
`checks` (por versión) y `history`. Únicos: mail más huella; y proveedor más número entre las aprobadas y cargadas. Un
disparador de la base rechaza cambiar o borrar `history`, en SQLite y en Postgres.

**Estados:** `received` (anotada, sin leer), `waiting`, `approved`, `rejected`, `loaded`.

**Produce:** `Store(url)`; `DeskConfig(let_alone=False, checks=CheckConfig(), reviewers=("Ana", "Bruno"), today=None,
reader="ai")`; `Refused(Exception)` con `.reason` y `.facts`; y `Desk(store, reader, config, fire)`, donde `reader` es
`Callable[[bytes, str], Reading]` y `fire(case_id)` avisa a n8n. Métodos: `take_in(data, file_name, mail_id, sender,
subject) -> dict`; `noticed(id)`; `show(id) -> dict`; `cases(state=None) -> list[dict]`; `pending() -> dict`;
`approve(id, by, version, values, confirmed) -> dict`; `reject(id, by, reason) -> dict`; `add_supplier(by, supplier)`;
`change_account(supplier_id, by, account)`; `entry(id) -> dict`; `loaded(id, saved) -> dict`; `catch_up()`.
- [x] Tests de recibir: el mismo mail dos veces es un solo caso; el mismo archivo en otro mail abre otro, frenado y con el
  número del primero; un PDF ilegible o un lector roto igual abren un caso; con todo bien queda en `waiting` y se avisa;
  con `let_alone=True` se aprueba sola; dos pedidos iguales a la vez dejan un caso.
- [x] Tests de decidir: los del Review Focus; una corrección vuelve a pasar por los controles; un control que no pasa se
  confirma por su nombre o se rechaza el pedido; una repetida no se confirma nunca; sin ficha del proveedor no se
  aprueba; un importe que no se entiende no se aprueba; quien firma está en la lista; rechazar pide un motivo; rechazada
  la primera, la repetida se puede aprobar; aprobar con otra cuenta no cambia la anotada; dos aprobadas con el mismo
  número las frena la base; el historial no se puede cambiar ni borrar.
- [x] Implementar. Los tests corren en SQLite, y en Postgres si está `P07_TEST_DB`. Commit.

### Tarea 4: lo que se carga en Dolibarr (`invoices/erp.py`)
**Produce:** `entry_for(case_id, final, supplier) -> dict` con todo escrito, para que n8n solo lo pase: `supplier.search`,
`supplier.create`, `invoice.search`, `invoice.create`; y `differences(final, saved) -> list[str]`.
Un renglón con su IVA solo si una alícuota de 0, 10,5, 21 o 27 da el impuesto exacto; si no, el neto y cada impuesto en
renglones sin IVA, y uno de diferencia si el total del papel no cierra. En moneda extranjera, con sus campos propios.
- [x] `test_one_vat_line_when_the_rate_is_exact`, `test_separate_lines_otherwise`, `test_difference_line`,
  `test_foreign_currency`, `test_odd_numbers_cannot_reach_the_search` y `test_what_was_saved_must_match` (moneda, total,
  número y que siga en borrador). Implementar. Commit.

### Tarea 5: la API y los lectores (`invoices/app.py`, `serve.py`, `record_samples.py`, `samples/`)
**De n8n, con `X-Api-Key`:** `POST /api/invoices`, `POST /api/invoices/{id}/noticed`, `GET /api/invoices/{id}/entry`,
`POST /api/invoices/{id}/loaded`, `GET /api/pending`. **De la persona:** `GET /api/invoices`, `/{id}`, `/{id}/pdf`,
`POST /{id}/approve`, `/{id}/reject`, `POST /api/suppliers`, `/api/suppliers/{id}/account`. `GET /invoices/{id}` es el
resumen en texto al que llevan los avisos, hasta que la etapa 4 ponga la página. `GET /healthz`.
- `serve.py --reader ai|rules|recorded [--today 2026-12-21]`: abre el puerto y carga el modelo mientras tanto; los pedidos
  esperan. Una lectura a la vez. Lee `.env` por su cuenta; las variables de entorno mandan.
- `samples/`: 8 facturas buenas y 9 trampas de la práctica, dibujadas por la fábrica, con lo que leyó la IA grabado en
  `readings.jsonl` (por huella del texto) y los ocho proveedores.
- [x] Tests: sin clave o con otra, 401; otro `Host`, 400; un pedido que no es JSON, 415 o 422; más de 26 MB, 413; un
  recorrido entero recibir → aprobar → cargada; el PDF baja con `nosniff` y solo como `application/pdf`; el lector grabado
  no contesta lo que no conoce; los avisos no traen renglones colados por el asunto del mail. Implementar.
- [x] Grabar las lecturas con el modelo (una sola vez, unos 2 minutos). Commit.

### Tarea 6: todo prendido (`compose.yaml`, `compose.gpu.yaml`, `Dockerfile`, `circuit/`, `make_keys.py`)
- `make_keys.py`: escribe `.env` con claves al azar; si ya existe, no lo pisa.
- `circuit/n8n/`: `start.sh` (la huella de la contraseña) y `setup.sh` (guarda copia de los flujos que haya, importa
  credenciales y flujos, publica). `circuit/dolibarr/`: `setup.php`, que corre en cada arranque, y `only-drafts.conf`, que
  deja pasar solo ver y crear proveedores y facturas. `circuit/postgres/`: una base y un usuario para cada uno.
- `compose.gpu.yaml`: la API corre en Windows con el modelo; `api` apunta a la compu.
- [x] Tests `test_p07_circuit.py`: puertos solo en `127.0.0.1`, imágenes con versión fija, toda variable del compose está
  en `.env.example`, `make_keys` no repite claves ni pisa. Levantarlo de cero y anotar tiempos. Commit.

### Tarea 7: los cuatro flujos (`flows/*.json`, `export_flows.py`)
1. **Invoice arrived:** correo → un ítem por PDF → API (5 intentos, 10 minutos de espera) → aviso → `noticed`. Un mail sin
   PDF también avisa. Si un PDF falla, los demás siguen y la ejecución queda marcada como fallada.
2. **Invoice approved:** `entry` → buscar o crear el proveedor → buscar o crear la factura → leerla → `loaded`.
3. **Daily reminder:** a las 9, cuántas esperan, y vuelve a mandar al flujo 2 las aprobadas sin cargar.
4. **Something failed:** qué flujo, en qué paso, por qué y el link para relanzarlo.
- [x] Tests `test_p07_flows.py`: ninguna clave en los archivos; los tres primeros nombran al cuarto como su flujo de
  errores; todo pedido reintenta; a Dolibarr solo van direcciones de la lista; ninguna valida ni paga. Commit.

### Tarea 8: usarlo y romperlo (`postbox.py`, `inbox.py`, `try_circuit.py`)
- `postbox.py send <pdf>... [--from --subject]` y `postbox.py read`; `inbox.py` con `list`, `show`, `approve`, `reject`,
  `add-supplier` y `change-account`.
- [x] `try_circuit.py` con mails de verdad: buena → firma → borrador en Dolibarr con el mismo total; suma que no da; varias
  en un mail; mail sin PDF; mismo mail dos veces; misma factura en otro mail; Python apagado → aviso → relanzar;
  Dolibarr apagado → aprobada → recordatorio → cargada una sola vez; n8n reiniciado; validar y pagar dan 403.
- [x] Correrlo entero en el modo grabado y las dos primeras con el modelo en la placa. Anotar lo que falló y arreglarlo.

### Tarea 9: cerrar
- [x] README (cómo se prende, el dibujo del circuito, qué pasa si algo se cae), `docs/experiments/p07_circuito.md` con los
  resultados, botones en `.vscode/launch.json`, `requirements*.txt`, `.github/workflows/tests.yml` con Postgres.
- [x] Tests, `ruff`, revisión del agente `revisor` y arreglos. Exportar y PR `etapa-3` en `invoice-inbox` (privado).
- [x] PROGRESO, ROADMAP y memoria. El merge espera el OK de Lucas.

## Lo que cambió al construirlo
- **Un PDF, una ejecución.** El flujo 1 se llama a sí mismo una vez por PDF, en vez de juntar los errores al final:
  n8n retoma desde el paso que falló, y con los errores juntos "Retry" no volvía a mandar nada.
- **El control diario de la casilla.** `GET /api/pending` pasó a ser `POST /api/daily-check`: además de contar lo pendiente,
  compara la casilla con lo que entró (`invoices/missed.py`). Con su base apagada más de un minuto, n8n marca el mail como
  leído y se olvida de él sin avisar.
- **Qué se compara al cargar:** número, fechas, moneda y total. No si sigue en borrador: la única que puede confirmarla es
  una persona, y entonces ya está donde tenía que estar.
- **`try_circuit.py` corre con las reglas a mano** (`READER=rules`), porque manda facturas nuevas en cada corrida y el
  lector grabado solo conoce las de `samples/`.
