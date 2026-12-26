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
