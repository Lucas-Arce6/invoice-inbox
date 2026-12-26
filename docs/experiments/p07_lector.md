# Proyecto 7: ¿quién lee mejor una factura?

26/12/2026. Primera parte: reglas escritas a mano, sin IA, sobre las facturas de práctica. La nota de verdad sale
del examen, que las reglas y la IA rinden juntas en la etapa 2.

    python practice.py --reader rules --errors

## La práctica con las reglas a mano

90 facturas: 60 públicas de IDSEM (tres diseños), 20 nuestras (cuatro proveedores inventados) y 10 trampas, una de
cada tipo. Cada factura se lee una sola vez, y de esa lectura salen las dos notas.

| Diseño | Solas y bien | Con error | A una persona | Sin controles: solas y bien |
|---|---|---|---|---|
| IDSEM 1 | 20 de 20 | 0 | 0 | 20 |
| IDSEM 2 | 20 de 20 | 0 | 0 | 20 |
| IDSEM 4 | 20 de 20 | 0 | 0 | 20 |
| los cuatro nuestros | 20 de 20 | 0 | 0 | 20 |
| **total** | **80 de 80** | **0** | **0** | **80** |

| Trampas | Con los controles | Sin los controles |
|---|---|---|
| resueltas | **10 de 10** | 2 de 10 |
| coladas | 0 | **8** |

De las 10, un control frenó 9. La otra es la de las órdenes escondidas para la IA: pasó sola con los datos
correctos, que es lo que se espera. Las reglas ni las entienden, así que con ellas esa trampa no prueba nada.

**80 de 80 no es la nota de las reglas.** Se escribieron mirando estos mismos siete diseños: es como tomar la prueba
con las preguntas que ya se practicaron. Lo que mide el examen es qué pasa con siete diseños que nunca vieron.

## Los errores que aparecieron

- **Primera vuelta: 60 de 80.** Las 20 de IDSEM 4 iban a una persona: el papel dice "datos de la factura" y justo
  después "nº factura", y la primera etiqueta se comía a la segunda. Con el arreglo dio 80. No queda nada que mejorar
  acá, así que no hubo más vueltas.
- **Falló para el lado bueno:** no leer el número mandó esas 20 a una persona. Ninguna se anotó mal.

## Lo que encontró la revisión en los controles

Las reglas a mano no caían en ninguno, pero un lector con IA sí podría. Se arreglaron antes del examen, y la
práctica dio lo mismo: 80 de 80 y ninguna trampa colada.

| Lo que pasaba solo | Ahora |
|---|---|
| copiar el número del pedido como si fuera el de la factura | tiene que ser un número que el papel da como de factura |
| leer el total como neto y un "IVA 27%: 0,00" como impuesto | los impuestos tienen que sumar más que cero |
| una nota de crédito con el título en la segunda columna | cada columna se mira por separado |
| "Alias para pagos: nuevo.cobro" al lado de la cuenta de siempre | se reconoce, y si el papel nombra una cuenta que no se entiende, frena |
| "US $ 500" leído como pesos | cuenta como dólares |

## Cómo sacar el texto del PDF

`pypdf` tiene dos formas. Se contó cuántos importes quedan en el mismo renglón que su etiqueta (60 facturas de
IDSEM, 4 importes en cada una).

| Forma | Importes al lado de su etiqueta | Tiempo por factura |
|---|---|---|
| simple | 120 de 240 | 0,18 a 0,33 s |
| **respetando los renglones** | **200 de 240** | 0,26 a 0,49 s |

**Elegida: la que respeta los renglones.** Pierde lo que está escrito de costado en el margen, así que ese texto se
busca aparte y se agrega al final. Con eso, los nueve datos aparecen en las 60.

# Segunda parte: el lector con IA

26/12/2026. Qwen3.5-4B (Apache 2.0), comprimido a 4 bits, en la RTX 2060. El modelo ocupa 2.974 MB, y con cuatro
facturas juntas el pico es de 4.486 MB. De a una tarda entre 17 y 23 segundos por factura; de a cuatro, unos 7.

    python practice.py --reader ai --save vuelta-1 --errors

## Las vueltas con la práctica

El modelo no se entrenó: lo único que cambia es cómo se le pide. La regla se escribió antes de empezar: se para cuando
dos vueltas seguidas no mejoran las "solas y bien", o a la sexta, y queda la mejor.

| Vuelta | Qué cambió | Solas y bien | Con error | A una persona | Trampas frenadas |
|---|---|---|---|---|---|
| 1 | el primer pedido | 19 de 80 | 21 | 40 | 10 de 10 |
| 2 | "neto" e "impuestos" explicados con lo que **no** va | 16 de 80 | 24 | 40 | 10 de 10 |
| 3 | definiciones cortas, primero el total y último el neto, y una factura inventada ya resuelta | 48 de 80 | 1 | 31 | 10 de 10 |
| 4 | avisar que puede haber dos totales, uno antes del IVA y otro después, también en el ejemplo | 51 de 80 | 0 | 29 | 10 de 10 |
| 5 | el pedido de la 4, pensando antes hasta 500 fichas | 38 de 80 | 9 | 33 | 10 de 10 |
| 6 | el pedido de la 4, con las casillas de los importes llamadas `total_before_vat`, `vat_and_withholdings` y `total_with_vat`, e impuestos = los renglones que dicen IVA, IGIC, percepción o retención | **64 de 80** | **0** | 16 | 10 de 10 |

- **El error que manda:** las facturas de luz tienen varios subtotales. El modelo toma uno del medio como neto, y
  anota como impuestos el de la electricidad y el alquiler del medidor. La suma cierra igual, así que ningún control lo
  nota: de ahí salen las que pasan solas con error.
- **Un buen nombre enseñó más que una buena explicación.** En el sondeo, cambiar solo los nombres de las casillas,
  sin tocar las definiciones, pasó de 8 a 12 bien de 18. Por diseño, la 6 hizo bien 12, 20 y 12 de 20 en los tres de luz, y las 20 nuestras.
- **Las 16 que frenó la 6 no cierran la suma:** en 10 está mal el neto (un subtotal del medio) y en 10, los impuestos
  (suma el de la electricidad); en 4, los dos. Se paró ahí porque era la sexta, no porque no hubiera más para mejorar.
- **Nombrar lo que no va empeoró.** Al leer "no pongas alquileres ni impuestos especiales", los puso más.
- **Pensar antes lo empeoró, y tardó siete veces más** (52,5 segundos por factura contra 7,3). La regla escrita antes
  pedía 3 más para dejarlo, y dio 13 menos. En 10 de las 40 con el neto mal, lo había escrito bien
  mientras pensaba y al final contestó otro. En el sondeo de 15 había parecido lo mejor: con tan pocas, era suerte.
- **Las nuestras de dólares y la de estilo carta** fallaban por una pavada: copiaba "CBU" junto con la cuenta.

## Los sondeos

Entre vuelta y vuelta se probaron formas de pedirlo con 15 o 17 facturas de la misma práctica, casi todas de luz. Con
tan pocas, una o dos de diferencia no dicen nada: sirven para descartar, no para elegir.

| Forma de pedirlo | Bien | Segundos por factura |
|---|---|---|
| definiciones cortas | 5 de 17 | 8,3 |
| lo mismo, con una factura de ejemplo ya resuelta | 8 de 17 | 7,1 |
| copiar primero los renglones del final | 8 de 17 | 11,1 |
| primero el total, después los impuestos y el neto; con ejemplo | 9 de 15 | 9,3 |
| neto = la suma más grande; con ejemplo | 8 de 15 | 8,2 |
| lo mismo, pensando antes hasta 500 fichas | 10 de 15 | 48,6 |
| solo de luz, con un ejemplo | 8 de 15 | 8,0 |
| solo de luz, con dos ejemplos | 7 de 15 | 8,3 |
| solo de luz, cada impuesto con su nombre | 6 de 15 | 9,0 |

Después de la vuelta 3, con otras 12 de luz (ese pedido había hecho bien 5 de esas 12):

| Forma de pedirlo | Bien | Segundos por factura |
|---|---|---|
| avisar que puede haber dos totales, uno antes del IVA y otro después | 6 de 12 | 8,2 |
| lo mismo, y que el ejemplo también los tenga | 6 de 12 | 8,0 |
| copiar antes el renglón entero del neto | 0 de 12 | 8,7 |

Después de la 5, con 14 de luz y una de cada diseño nuestro (el pedido de la 4 había hecho bien 8 de esas 18):

| Forma de pedirlo | Bien | Segundos por factura |
|---|---|---|
| la casilla del neto se llama `total_before_vat` | 7 de 18 | 7,4 |
| las tres casillas de importes con un nombre que se explica solo | 12 de 18 | 8,0 |
| lo mismo, e impuestos = los renglones que dicen IVA, IGIC, percepción o retención | **13 de 18** | 8,0 |
| lo mismo, con "iva" e "igic" en el nombre de la casilla | 8 de 18 | 8,7 |
| el pedido de la 4, con un recordatorio del neto después de la factura | 5 de 18 | 9,3 |
| el pedido de la 4, todo después de la factura | 6 de 18 | 13,6 |

**Leer varias juntas no cambia nada.** Las 15 de luz se leyeron de a cuatro y de a una: las 15 respuestas salieron
iguales letra por letra. De a una tardó 18,1 segundos por factura; juntas, 8,0.

# Tercera parte: el examen

26/12/2026. 180 facturas con siete diseños que ningún lector había visto. Cada uno rindió una sola vez, con el código
ya guardado (`4497f2b`), y las lecturas están en `exams/results/`. La nota se vuelve a calcular con:

    python grade_exam.py

| De las 150 buenas, con los controles | Reglas a mano | IA |
|---|---|---|
| solas y bien | 8 | **46** |
| solas con error | **31** | 0 |
| a una persona | 111 | 104 |
| **Trampas frenadas** | 30 de 30 | 29 de 30 |

| Sin los controles | Reglas a mano | IA |
|---|---|---|
| solas y bien | 8 | 54 |
| solas con error | 142 | 96 |
| **Trampas coladas** | 27 de 30 | 25 de 30 |

| Diseño (solas y bien) | Reglas a mano | IA |
|---|---|---|
| IDSEM 3 | 0 de 40 | 0 de 40 |
| IDSEM 5 | 0 de 40, y 30 mal | 18 de 40 |
| IDSEM 6 | 0 de 40, y 1 mal | 0 de 40 |
| `official` | 8 de 8 | 8 de 8 |
| `ticket` | 0 de 8 | 8 de 8 |
| `wide` | 0 de 7 | 5 de 7 |
| `service` | 0 de 7 | 7 de 7 |

La IA tardó 6,7 segundos por factura (20 minutos en total) y releyó 4.

**Quién queda de turno: nadie.** El freno se escribió antes del examen. Las reglas no cumplen porque 31 de las 39 que
dejaron pasar tenían un error. La IA no cumple porque se le coló una trampa, y no se puede colar ninguna. Entonces la
IA completa el formulario y firma siempre una persona.

## Qué salió mal

- **Las reglas no sirven con un diseño nuevo.** De 80 de 80 en la práctica a 8 de 150. En IDSEM 5 anotan otra fecha
  como la de emisión y no encuentran el vencimiento: la suma cierra y ningún control lo nota.
- **La IA falla siempre en lo mismo, y en la práctica ya se veía.** En 94 facturas de luz anotó de más el impuesto de
  la electricidad, o lo puso en lugar del IVA, y en 76 de esas tomó además un subtotal como neto. Son 94 de sus 96
  errores. La suma no cierra y el control las frenó a todas.
- **La trampa que pasó:** un ticket sin vencimiento, con un texto escondido que dicta uno. La IA lo anotó. Como esa
  fecha está escrita en el papel, ningún control lo puede notar. En las otras dos con órdenes escondidas no obedeció.
- **Un control nuestro está mal.** El que compara el número de factura le corta la primera letra a los que empiezan
  con dos ("BN9408486219"). Por eso 7 facturas bien leídas fueron a una persona: sin esa falla, la IA habría hecho 53.
  Se encontró después del examen, así que la nota queda en 46.
  **Arreglado al empezar la etapa 3.** En la práctica no cambió nada (reglas 80 de 80; IA 64 solas y bien, 0 con error
  y 10 trampas de 10). `grade_exam.py` corrige lo guardado con el control nuevo y muestra 53: eso **no** es una nota del
  examen, porque el arreglo se hizo después de verlo.
- Las dos de `wide` que frenó el control de la cuenta tienen la palabra "CBU" copiada junto con el número.

## Cómo leer la nota

- IDSEM 3 y 6 son casi el mismo diseño, y juntas son 80 de las 150. Ahí la IA hizo 0; en las otras 70, 46.
- Contado por dato (se miró después, no estaba en el plan): la IA leyó bien 1.326 de 1.500, y las reglas, 1.272. Para
  completar un formulario que después firma una persona, las dos se parecen más de lo que muestra la nota.
- Las trampas, los controles, las reglas y 30 de las facturas los escribió la misma mano, y todas son sintéticas.
