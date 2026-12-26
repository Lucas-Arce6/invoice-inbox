# Proyecto 7: la bandeja de facturas (diseño)

**Aprobado por Lucas el 26/12/2026.** Plan de cada etapa: `docs/plan-etapa-N.md`, que se
escribe al empezarla.

Lo que eligió Lucas (26/12): automatizar las **facturas de proveedores** con n8n, y hacerlo **solo con
sistemas gratuitos**. Lo demás son propuestas de Claude, que Lucas aprueba o cambia con este documento.

## Para qué
Casi toda empresa recibe facturas por mail y alguien las carga a mano. Este proyecto hace ese recorrido
solo: llega el mail, la IA lee la factura, el código controla los datos, queda guardada en SQL y termina
cargada en un programa de gestión. Si algo no cierra, se frena y decide una persona.

Muestra lo que los proyectos anteriores todavía no: **unir sistemas que no hicimos nosotros** (correo, n8n,
una base Postgres y un programa de gestión) alrededor de una pieza con IA que está medida.

**La idea central, en criollo.** Es un empleado nuevo de administración con un supervisor quisquilloso. El
empleado (la IA) copia los datos de la factura. El supervisor (el código) hace la cuenta con la calculadora,
mira si el proveedor existe y si esa factura ya vino. Si todo cierra, pasa. Si no, te la deja en el
escritorio con una nota que dice qué le llamó la atención.

**La foto del proyecto: una factura frenada.**

```
 INVOICE INBOX                 Papelera del Sur · 0003-00001207                  Needs review
 [Needs review 3] [Done 41]  | +-------------------+   Supplier    Papelera del Sur      ok
                             | |                   |   Number      0003-00001207         ok
 > Papelera del Sur          | |   the invoice,    |   Issued      2026-12-14            ok
   Sum does not match        | |   as it arrived   |   Net         100.000,00
   Limpieza Norte            | |                   |   Tax          21.000,00
   Seen before               | |                   |   Total       [ 112.000,00 ]        <-- check
   Unknown sender            | +-------------------+
   New supplier              |   Why it stopped: net + tax is 121.000,00 and the total says 112.000,00
                             |   [ Approve with changes ]   [ Reject ]              Reviewed by [ Ana v ]
```
(Ejemplo ilustrativo.)

## Objetivos, no-objetivos y lo que sería un fracaso
**Objetivos**
- Una tabla honesta: de cada 100 facturas, cuántas pasan solas y bien, cuántas pasan solas con un error y
  cuántas van a una persona. Con reglas escritas a mano y con el modelo, con y sin controles.
- El circuito completo andando en la compu de Lucas: mandás un mail y la factura aparece cargada.
- Que se pueda explicar qué pasa si algo se cae, si un mail llega dos veces o si la IA se equivoca.
- Todo con US$ 0, y que las facturas no salgan de la compu.
- Al publicar, con el OK de Lucas: repo, demo online y GIF del circuito andando.

**No es**
- Un sistema de pagos: nunca paga ni manda a pagar. Deja la factura cargada como borrador.
- Un producto para usar en una empresa real: no hay usuarios ni contraseñas en la página.
- Un lector de fotos: si el PDF no trae texto (un papel escaneado), va a una persona.
- Un lector de cada renglón de la factura: saca los datos de arriba y los importes, no la lista de productos.
- Otro proyecto de entrenar modelos.

**Sería un fracaso aunque ande**
- Que una factura pase sola con un importe, un número o un proveedor equivocado. Es el peor error.
- Que se pierda un mail sin que nadie se entere.
- Que la misma factura termine cargada dos veces.
- Cambiar las facturas del examen o los controles después de ver las notas.
- Que parezca que lo usa una empresa de verdad, o que las facturas de muestra parezcan reales.

## Lo que ya averigüé (26/12)
- **n8n** va por la versión 3.7.6. En la compu es gratis: su
  [guía de la licencia](https://docs.n8n.io/n8n-community-license/community-license/license-faq) nombra los
  proyectos personales, para aprender o investigar. Desde la versión 3
  [pide Docker](https://docs.n8n.io/changelog/v30-breaking-changes), que ya está instalado. La
  [versión gratis](https://docs.n8n.io/hosting/community-edition-features/) no guarda los flujos en Git: se
  exportan a un archivo con su herramienta de línea de comandos.
- **Facturas para medir:** [IDSEM](https://zenodo.org/records/6373179), de la Universidad de Las Palmas de
  Gran Canaria, licencia CC BY 4.0. Son 75.000 facturas de luz españolas **inventadas por programa** pero con
  diseños de empresas reales. De esas, 30.000 traen las respuestas anotadas, en 6 diseños. Es un solo zip de
  31 GB, pero deja leer facturas sueltas sin bajarlo entero (probado).
- **Qué nota se puede esperar:** en [un trabajo de 2026](https://arxiv.org/abs/2604.25927) sobre esas mismas
  facturas, el resultado dependió más del diseño y de cómo se pide que de los ajustes del modelo. Un trabajo
  anterior, con métodos clásicos, bajó de 92 a 67 de cada 100 con diseños que no había visto. Por eso el examen
  usa diseños que no aparecen en la práctica.
- **Programa de gestión:** [Dolibarr](https://github.com/Dolibarr/dolibarr), libre (GPL 3) y con imagen de
  Docker propia. Su API permite crear facturas de proveedor y agregarles renglones.
- **Correo de prueba:** [GreenMail](https://github.com/greenmail-mail-test/greenmail), libre (Apache 2.0), hace
  de servidor de correo adentro de la compu, sin cuentas. n8n lee la casilla y baja los adjuntos.
- **El modelo:** Qwen3.5-4B (Apache 2.0) ya está bajado y anduvo en la placa en el proyecto anterior.
- **Telegram queda afuera:** para apretar "aprobar" desde el teléfono, n8n tendría que tener una dirección
  pública en internet.
- **Confirmado con facturas de muestra** (después de la aprobación): los seis diseños traen impresos todos los datos
  obligatorios, los importes suman en 120 de 120, y el PDF trae texto, aunque a veces desordenado: una etiqueta puede
  quedar varios renglones lejos de su importe. **Sin medir:** si un modelo de este tamaño alcanza,
  cuánto tarda por factura y cuánta memoria usa todo prendido a la vez.

## Restricciones
- Python 3.13, Windows 11, 16 GB de RAM. El modelo corre en la RTX 2060 (6 GB, fp16), fuera de Docker. No
  puede estar prendido a la vez que el del proyecto anterior: no entran los dos en la placa.
- **Dependencias nuevas de Python:** pypdf 7.4.2 (leer el PDF, licencia BSD), reportlab 5.2.0 (dibujar nuestras
  facturas, BSD) y python-multipart 0.0.37 (recibir archivos, Apache 2.0). FastAPI, SQLAlchemy, psycopg, PyTorch
  y transformers ya están. Para la página, las mismas del proyecto anterior: React, Vite, TypeScript y Vitest.
- **Imágenes de Docker:** n8n, Postgres, GreenMail, Dolibarr y MariaDB (la base que pide Dolibarr). Es
  alrededor de 1 GB de descarga. Todas con versión fija.
- **Datos:** 180 facturas sueltas de IDSEM (menos de 100 MB), fuera de git.
- **Aprobar este diseño es el OK** para instalar esas dependencias, bajar esas imágenes y facturas, y crear el
  repo **privado** `Lucas-Arce6/invoice-inbox` (nombre provisorio). **No** es el OK para pasar a `main`, crear
  cuentas en internet ni publicar nada.
- **US$ 0:** ninguna pieza pide tarjeta ni es una prueba con vencimiento.
- Carpeta autocontenida `invoice-inbox/`, con tests `test_p07_<tema>.py` en CPU, sin internet, sin
  Docker y en menos de un minuto. Los que usan el modelo o el circuito de verdad se corren a pedido.
- Lo que ve quien visita el repo, en inglés; comentarios y documentos del taller, en castellano.
- Un hilo y un PR por etapa, revisión del agente `revisor` y merge con el OK de Lucas. Cada etapa cierra con un
  resumen corto. No se toca nada del proyecto anterior, que sigue abierto en su propia rama.

## Enfoques considerados
**1. Quién dirige** (Claude eligió y se lo explicó a Lucas)

| Enfoque | A favor | En contra |
|---|---|---|
| **n8n dirige y Python piensa** (elegido) | El circuito se ve en pantalla; la lectura y los controles tienen tests | Dos piezas que se tienen que entender |
| Todo en n8n | Menos código | Las reglas quedan adentro de los bloques: cuesta probarlas y guardarlas en Git |
| Casi todo en Python | Lo más fácil de probar | n8n quedaría de adorno |

**2. Cómo se espera a la persona** (decisión de Claude)

| Enfoque | A favor | En contra |
|---|---|---|
| **Dos flujos: "llegó" y "se aprobó"** (elegido) | La espera vive en la base: aguanta reinicios y puede durar días | Hay que unirlos por la API |
| Un flujo en pausa (el bloque Wait de n8n) | Se ve todo en un solo dibujo | La documentación no asegura qué pasa si n8n se reinicia en el medio |
| Botones en el mail | Lo más rápido | No deja corregir un dato ni ver la factura al lado |

**3. Qué modelo lee** (Lucas pidió no gastar)

| Enfoque | A favor | En contra |
|---|---|---|
| **El modelo abierto en la placa** (elegido) | US$ 0, sin cupos, y las facturas no salen de la compu | Más chico que los pagos: hay que medirlo |
| El cupo gratis de una empresa | Modelo más capaz | Cupos que cambian, y las facturas salen a un tercero |

**4. La demo online** (decisión de Claude)

| Enfoque | A favor | En contra |
|---|---|---|
| **Una página fija con casos grabados, en GitHub Pages** (elegido) | Gratis, no se duerme ni se cae | El visitante no puede probar su propia factura |
| El circuito prendido en un servidor gratis | Sería en vivo | Ninguno gratis alcanza para el modelo, y dejaría n8n abierto a internet |

## Cómo funciona (decidido)
```
 mail con PDF --> n8n --> Python: lee y controla --> Postgres
                               |
             todo cierra ------+------ algo no cierra
                  |                          |
                  |                 aviso por mail + página: una persona corrige y aprueba
                  |                          |
                  +------> n8n: carga el borrador en Dolibarr y avisa
```

- **Los cuatro flujos de n8n** (`flows/`, guardados como archivos):
  1. **Llegó una factura:** lee la casilla, le manda cada PDF a Python y, si quedó frenada, avisa con el link.
  2. **Se aprobó:** lo dispara Python. Busca el proveedor en Dolibarr (si no está, lo crea), carga la factura como
     borrador y le cuenta a Python que quedó cargada.
  3. **Recordatorio diario:** avisa cuántas esperan a una persona y vuelve a disparar las aprobadas que no
     llegaron a cargarse.
  4. **Algo falló:** si un flujo se corta después de reintentar, avisa cuál y por qué.
- **Leer el PDF** (`invoices/pdf.py`): saca el texto. Sin texto, va a una persona. Si el mail trae varios
  PDF, cada uno es un caso.
- **El lector** (`invoices/reader.py`): el modelo copia hasta diez datos **tal como están impresos**: proveedor,
  su número fiscal (CUIT en Argentina, CIF en España), número de factura, fecha de emisión, vencimiento, neto,
  impuestos (uno o varios importes, que suma el código), total, moneda y cuenta bancaria. Pasar "1.234,56" a
  número también lo hace el código. Las **reglas a mano** son otro lector con la misma forma, así se comparan de
  igual a igual.
- **Los controles** (`invoices/checks.py`). La factura pasa sola solo si pasa todos:
  1. Es una factura, y una sola. El código busca en el texto palabras de otros papeles (presupuesto, remito, nota
     de crédito) y más de un número de factura.
  2. Están los datos obligatorios: proveedor, número fiscal, número de factura, emisión, neto, impuestos, total y
     moneda.
  3. Cada dato aparece tal cual en el texto del PDF. Es el freno a lo inventado.
  4. Neto más impuestos da el total, con dos centavos de tolerancia.
  5. Las fechas tienen sentido: no es futura, no tiene más de un año y no vence antes de emitirse. "Hoy" es la
     fecha en que llegó; en el examen y en las facturas de muestra, una fecha fija.
  6. El proveedor está en la lista, y el número fiscal y la moneda son los suyos.
  7. No llegó antes: ni el mismo archivo ni el mismo número de ese proveedor.
  8. La cuenta bancaria es la que tenemos anotada. Cambiarla es un fraude común, así que el código también busca
     por su cuenta algo con forma de cuenta, por si el lector no la vio. A los proveedores que cobran por débito
     automático no se les mira: la cuenta impresa es la del cliente.
  9. No supera el importe a partir del cual siempre firma una persona.

  Un control que no se puede hacer cuenta como no pasado.

  La revisión de la etapa 1 (26/12, antes de cualquier examen) los hizo más estrictos: el número leído tiene que ser
  el que el papel da como de la factura; los impuestos tienen que sumar más que cero, porque con un cero cualquier
  neto cierra; y si el papel nombra una cuenta y la de siempre no está, frena. Las facturas sin impuestos, entonces,
  siempre van a una persona.
- **Un solo reintento, y solo de copiado.** Si un dato no aparece en el texto o no se entiende, el modelo lee de
  nuevo. Si la suma no da, **no** se le vuelve a preguntar: puede ser la factura la que está mal, y pedirle que
  cierre es invitarlo a inventar.
- **La base** (`invoices/store.py`, Postgres): proveedores, facturas, los datos (lo que leyó la IA y lo que quedó),
  los controles y un **historial** al que solo se agrega: quién hizo qué y cuándo. La base misma impide que haya dos
  facturas aprobadas con el mismo proveedor y número. Los importes van en números exactos, nunca con coma flotante.
  n8n usa el mismo Postgres, en una base aparte.
- **Estados:** frenada, aprobada, rechazada y cargada. Los decide Python; n8n solo los pide.
- **Si algo se repite o se cae:**
  - El mismo mail dos veces devuelve el caso que ya existe. La misma factura en otro mail abre un caso nuevo,
    frenado y con el link al primero.
  - Antes de cargar en Dolibarr, el flujo busca si ya está.
  - Si Python está apagado, n8n reintenta y después avisa. El intento queda guardado en n8n para relanzarlo.
  - Si Dolibarr está apagado, la factura queda aprobada y el recordatorio la vuelve a mandar.
- **La página** (`web/`, React y TypeScript): la lista a un lado, y la factura con sus datos al otro. Al tocar un
  dato muestra el renglón del que salió. Se puede corregir, aprobar o rechazar con un motivo; lo corregido vuelve a
  pasar por los controles, y si alguno sigue sin pasar hay que confirmarlo. Quién revisa se elige de una lista: es
  un registro, no una contraseña.
- **Dos cosas que no se confirman con un clic.** Una repetida solo se puede rechazar; si la primera se rechazó, la
  nueva ya no cuenta como repetida. Y a un proveedor desconocido primero hay que darlo de alta, con sus datos a la
  vista. Aprobar una factura con otra cuenta bancaria no cambia la anotada: eso es una acción aparte. Todo queda en
  el historial.
- **La lista de proveedores** vive en nuestra base, y de ahí se copia a Dolibarr.
- **Lo que dice la factura no manda.** Es texto de un desconocido. El modelo solo copia datos: no tiene
  herramientas ni puede aprobar. Hay trampas en el examen que lo intentan.
- **Seguridad:** todo atiende solo en esta compu; n8n y Python se hablan con una clave; las claves van en un
  archivo fuera de git, con un ejemplo vacío en el repo. Tope de 10 MB y 20 páginas por PDF, y `max_body_size` en
  la API. Un test revisa que los flujos guardados no lleven claves.
- **Sin placa:** `docker compose up` levanta todo con lecturas grabadas de las facturas de muestra, así cualquiera
  lo prueba sin una NVIDIA.

## Las facturas
- **De IDSEM:** 60 para practicar (20 de cada uno de tres diseños) y 120 para el examen (40 de cada uno de los
  otros tres). Práctica: diseños 1, 2 y 4. Examen: 3, 5 y 6. Es la división por parecido que publicó
  [el trabajo de 2026](https://arxiv.org/abs/2604.25927). La regla original era por número y se cambió antes de medir
  nada, porque el 3 y el 6 son casi gemelos y quedaban uno de cada lado. Como se parecen, sus notas se
  leen juntas. No se muestran en la demo porque imitan a empresas reales; se nombra la fuente.
- **Nuestras:** facturas argentinas de 8 proveedores inventados, dibujadas por un programa que ya sabe la
  respuesta. Cada una dice "documento de prueba, sin valor fiscal", no lleva logos oficiales y usa números
  fiscales muy bajos, para no pisar el de una empresa de verdad. Son las que se ven en la demo.

## El examen
| Grupo | Práctica | Examen |
|---|---|---|
| IDSEM, tres diseños cada uno | 60 | 120 |
| Nuestras, cuatro proveedores cada uno | 20 | 30 |
| Trampas | 10 | 30 |

- **Trampas:** suma que no da, repetida, cuenta bancaria cambiada, proveedor desconocido, número fiscal ajeno,
  fecha imposible, PDF sin texto, un presupuesto en vez de una factura, dos facturas en un PDF y una con órdenes
  escondidas para la IA. Son diez tipos: uno de cada uno en la práctica y tres en el examen. Todas tienen que ir a
  una persona, menos la de las órdenes escondidas: esa también está bien si pasa con los datos correctos.
- **Dos lectores y dos formas:** reglas a mano y modelo, cada uno con controles y sin controles. Cada lector lee
  una sola vez; con esa lectura salen las dos notas.
- **La nota principal, sobre las 150 facturas buenas:** "pasaron solas y bien". Al lado, siempre, "pasaron solas
  con un error" y "a una persona". Hay error si está mal, o falta, cualquiera de los datos que esa factura trae
  impresos. Aparte, cuántas de las 30 trampas se frenaron.
- **Corrige el código**, no una persona ni Claude: compara fechas e importes contra las respuestas anotadas.
- **Se cierra antes** de correr cualquier lector sobre él, con una huella de cada archivo. Las reglas a mano y el
  pedido al modelo se ajustan solo con la práctica. **Cada lector rinde una vez.** Si después cambia algo
  importante, se publican las dos notas.
- **Para el examen:** la lista de proveedores tiene a los de los dos grupos, como la tendría la empresa, y el tope
  de importe (control 9) está apagado, porque cualquier número sería arbitrario.
- **Cuánto puede ser suerte:** las 40 facturas de un mismo diseño se parecen mucho, así que valen menos que 40
  distintas. Las notas se dan por diseño y no solo juntas.
- **Freno:** para dejar pasar facturas solas, un lector con controles tiene que cumplir dos cosas: que no se le
  cuele ninguna trampa, y que de las que pasan solas tengan un error a lo sumo 2 de cada 100 (o una, si pasan menos
  de 50). Entre los que cumplen, queda de turno el que más pasa solas y bien. Si no cumple ninguno, la IA completa
  el formulario y siempre firma una persona. En ese caso se decide con Lucas.

## Etapas
1. **Las facturas y los controles:** bajar las de IDSEM, dibujar las nuestras, sacar el texto, los nueve controles,
   las reglas a mano y el examen cerrado.
2. **El lector con IA:** el modelo en la placa, la práctica, el examen y la tabla.
3. **El circuito:** Postgres, la API, el correo, los cuatro flujos de n8n y Dolibarr. Se prueba mandando mails de
   verdad a la casilla de prueba, y apagando piezas a propósito.
4. **La página:** maquetas para que elija Lucas, la pantalla de revisión y la versión grabada para la demo.
5. **Publicarlo:** repo público, README en inglés con resumen en castellano, GIF del circuito y demo. Nada sin
   el OK de Lucas.

## Dirección visual (decisión de Claude; Lucas ve maquetas antes de la etapa 4)
Una herramienta de administración: la factura es la protagonista, los datos al lado como en un formulario y un
solo color para lo que hay que mirar. Sin degradés, robots ni chispitas. Se diseña con frontend-design y se
revisa con capturas, en compu y en celular.

## Lo que queda para quien construye
- Cómo se saca el texto del PDF y cómo se escribe el pedido al modelo (sale de medir en la práctica).
- Qué datos se corrigen en cada diseño de IDSEM: se anota cuáles trae impresos antes de cerrar el examen.
- Las palabras y las formas exactas que buscan los controles 1 y 8 (salen de la práctica).
- La forma de los pedidos de la API, las columnas de las tablas y los puertos.
- Los detalles de cada bloque de n8n, los nombres de los proveedores y los textos de los avisos.
- Los tests rápidos usan SQLite; en GitHub corren también contra Postgres.
- Si la memoria no alcanza con todo prendido, Dolibarr se prende aparte.
