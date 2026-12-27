# Etapa 4: la página de revisión y la demo grabada (plan de implementación)

> **Para agentes:** usar superpowers:executing-plans (ejecución nativa, como en las etapas anteriores) tarea por
> tarea, con tests primero. Los pasos usan casillas (`- [ ]`) para seguir el avance.

**Estado:** tareas 1 y 3 hechas. Lucas eligió la maqueta A con el círculo rojo y el sello de la B, y aprobó pdf.js y la
tipografía (26/12).

**Objetivo:** el link del aviso abre la factura al lado de lo que se leyó. La persona ve de dónde salió cada dato,
corrige, firma o rechaza. La misma página, con casos grabados, queda lista para publicar como demo.

**Arquitectura:** la página (`web/`) es un programa aparte, en TypeScript, que habla solo con la API y no decide nada:
los controles siguen en Python. En la demo, en lugar de la API contesta un archivo con respuestas grabadas de la API de
verdad.

**Stack:** React 19.3.1, Vite 8.4.4, TypeScript 7.1.2 y Vitest 5.1.2, las del diseño. **Una dependencia nueva,
aprobada:** pdfjs-dist 6.5.438 (Mozilla, Apache 2.0).

**Spec:** `docs/diseno.md`

## Decisiones técnicas
- **El papel lo dibuja pdf.js.** Un PDF metido en la página con lo que trae el navegador no se puede marcar, y en el
  celular muchas veces ni se ve. pdf.js lo dibuja y dice dónde está cada palabra: con eso se marca el dato.
- **"Acá no hay nada escrito".** Cuando un dato sale de texto escondido, su lugar en la hoja dibujada es un rectángulo
  liso. La página mira esos puntos y avisa. Sirve para letra blanca, minúscula o tapada, sin adivinar el truco. Es un
  aviso de la página y no un décimo control: el examen se rindió con nueve y no se toca.
- **Probar una corrección sin firmar** es un pedido nuevo a la API. La página no copia las reglas en TypeScript: dos
  versiones de los controles terminarían diciendo cosas distintas.
- **La demo es grabada, y lo dice.** Trae lo que contestó la API para cada caso de muestra: firmar así, confirmar lo que
  no pasa, la corrección propuesta y rechazar. Otra corrección no se simula: la página avisa que esa no está grabada.
- **La página, solo en inglés,** como los avisos y los motivos que escribe la API.

## Restricciones globales
- Todo en `invoice-inbox/`. `exams/`, el lector, las reglas y los controles no se tocan. Nadie pasa solo.
- Atiende solo en `127.0.0.1`. La página carga solo archivos propios (CSP) y no corre nada que venga en un PDF.
- Un solo color para lo que hay que mirar. Se lee en 360 de ancho, con teclado y con `prefers-reduced-motion`.
- Tests de Python en CPU, sin internet y sin Docker; los de la página, con Vitest, sin navegador.
- En la demo solo van las facturas de `samples/`, que son inventadas. Publicarla es la etapa 5 y pide el OK de Lucas.

## Lo que más puede fallar sin que lo note una tarea (Review Focus)
1. **La factura trae HTML o un link** en el nombre del proveedor, el archivo o el asunto: se ve escrito y no se ejecuta
   (tarea 4, `page.test.tsx`).
2. **Otra persona firmó mientras yo miraba:** la página lo dice y muestra cómo quedó, sin perder lo escrito (tarea 4).
3. **Se marca el dato equivocado:** el mismo importe está en un renglón y en el total. Se marca el que está con su rótulo
   y, si hay duda, todos (tarea 3, `find.test.ts`).
4. **El PDF no se puede dibujar** (roto, con clave, foto): el formulario anda igual y hay un link para bajarlo (tarea 4).
5. **La demo contesta distinto que la API:** se graba con la API y un test compara las dos (tarea 5).

## Tareas

### Tarea 1: lo que le falta a la API (`invoices/desk.py`, `invoices/words.py`, `invoices/app.py`)
**Produce:** `Desk.try_out(case_id, version, values) -> dict` y `POST /api/invoices/{id}/check`: los controles con esas
correcciones, sin guardar nada, y `blocked`, lo que no se arregla confirmando (repetida, sin ficha o un dato que no se
entiende). Cada control sale con `why` (el motivo escrito) y `fields` (qué datos marcar).
`GET /api/desk`: quiénes firman y qué lector está de turno.
- [x] Tests que fallan: `test_trying_changes_nothing` (ni estado, ni versión, ni historial);
  `test_trying_says_what_signing_would_say`; `test_every_failed_check_says_why_and_where`;
  `test_only_a_waiting_case_can_be_tried` (409). Implementar. Commit.

### Tarea 2: servir la página (`invoices/app.py`, `serve.py`, `Dockerfile`)
- `/`, `/invoices` y `/invoices/{id}` entregan la página: son los links que ya mandan los avisos. El resumen en texto
  queda en `inbox.py`. Sin la página armada, esas direcciones siguen dando el texto.
- [ ] Tests que fallan: `test_the_link_in_a_notice_opens_the_page`; `test_the_page_loads_only_its_own_files`;
  `test_a_pdf_still_cannot_run_anything`; `test_without_the_page_the_text_is_there`. Implementar. Commit.
- [ ] La imagen de Docker arma la página en una caja con Node, como en el proyecto anterior.

### Tarea 3: encontrar el dato en el papel (`web/src/paper.ts`, `web/src/find.ts`)
**Produce:** `open(pdf) -> hojas con sus palabras y lugares`; `find(sheets, field, value) -> Box[]`;
`blank(pixels, box) -> boolean`, que dice si ahí no se ve nada.
- [x] Tests que fallan (`find.test.ts`, con las palabras de `samples/` ya sacadas): los diez datos de las facturas de
  muestra; un dato partido en dos pedazos; un importe repetido; uno que no está; el vencimiento de `trap-orders.pdf` da
  "no se ve" y ningún otro de `samples/` lo da. Implementar. Commit.

### Tarea 4: la página (`web/`)
**Produce:** la lista (para revisar y terminadas), la factura, los datos, los motivos, firmar, rechazar con motivo, dar de
alta un proveedor, cambiar la cuenta anotada (aparte de firmar) y el historial. Aspecto: la maqueta A, con el círculo
rojo y el sello de la B.
- [x] Tests que fallan (`page.test.tsx`, `state.test.ts`): los del Review Focus; una repetida solo deja rechazar y lleva a
  la primera; sin ficha del proveedor no deja firmar; cada control que no pasa se confirma por separado; corregir vuelve
  a pedir los controles y borra lo confirmado; cada estado y cada motivo de PDF ilegible se dibujan.
- [x] Implementar. Probarla en el navegador en 1280, 720 y 390, y con teclado.

### Tarea 5: la demo grabada (`record_demo.py`, `web/src/recorded.ts`)
**Produce:** `web/src/demo.json` con las respuestas de la API; `npm run build:demo` le suma los PDF de `samples/` y arma una carpeta
que anda sola en cualquier servidor de archivos. Una línea arriba dice que es una demo grabada con facturas inventadas.
- [x] Tests que fallan (`tests/test_p07_demo.py`): `test_the_demo_says_what_the_api_says`; `test_no_keys_or_paths`;
  `test_only_samples`. En Vitest: firmar, corregir, rechazar y volver a empezar sin red. Implementar. Commit.

### Tarea 6: probar el circuito con la página y cerrar
- [x] Con todo prendido: mandar un mail, abrir el link del aviso, corregir, firmar y ver el borrador en Dolibarr. Lo mismo
  con una rechazada y con la del texto escondido. `try_circuit.py` sigue dando 12 de 12.
- [x] README, `launch.json`, tests de la página en GitHub, revisión del agente `revisor`, arreglos y todos los tests.
- [ ] PROGRESO, ROADMAP, memoria y PR `etapa-4` en `invoice-inbox` (privado). El merge espera el OK de Lucas.
