# Proyecto 7: ¿qué pasa si algo se cae?

26/12/2026. El circuito entero, prendido en la compu: correo, n8n, la API, Postgres y Dolibarr. Un programa manda mails
de verdad con facturas nuevas, firma, apaga piezas a propósito y mira qué quedó en cada lado.

    docker compose up -d --build --wait     (en la carpeta del proyecto, con READER=rules)
    python try_circuit.py

## Los resultados

Prendido desde cero, con las reglas a mano como lector: 12 de 12 bien. Prender todo llevó 2 minutos, con los programas
ya bajados.

| Prueba | Qué se mira | Tardó |
|---|---|---|
| Una factura buena | Aviso, firma y borrador en Dolibarr con el mismo total | 4 s |
| Varias en un mail | Una buena y una con la suma mal: a cada una lo suyo | 15 s |
| Un mail sin PDF | La oficina se entera | 13 s |
| Todo repetido | El mismo mail es un caso; la misma factura en otro mail, uno que solo se puede rechazar | 32 s |
| Solo borradores | Confirmar, pagar y borrar en Dolibarr están cerrados | 0 s |
| La API apagada, con dos PDF en el mail | Dos avisos, y *Retry* los trae a los dos | 102 s |
| n8n muere con una factura en la mano | Al volver avisa cuál soltó | 34 s |
| Dolibarr apagado al firmar | La firma queda, y se carga una sola vez | 72 s |
| n8n apagado al firmar | Lo carga el recordatorio | 52 s |
| Un mail que n8n marcó como leído y olvidó | El control diario lo encuentra en la casilla | 22 s |
| Se reinicia la base | Se reconectan solos | 10 s |
| Se reinicia el correo | n8n vuelve a escuchar | 14 s |

Con el modelo en la placa se corrieron las dos primeras, y también salieron bien: 90 y 59 segundos. Cada lectura lleva
unos 20, porque en el circuito entran de a una (los 7 del examen eran leyendo de a cuatro). La de 90 además esperó a
que terminara otra factura.

## Lo que encontró la prueba

- **"Retry" no volvía a mandar la factura.** El primer flujo juntaba los errores y fallaba al final, para que un PDF
  malo no frenara a los demás. Pero n8n retoma desde el paso que falló, y ese era el último: apretar *Retry* repetía el
  error sin mandar nada. Ahora cada PDF corre en su propia ejecución, y la falla queda en el paso que de verdad falló.
- **n8n quedaba sordo si se reiniciaba el correo.** Figuraba conectado y no avisaba nada. Recuerda el número del último
  mail para no leerlo dos veces, y el correo de prueba, que vive en memoria, volvía a numerar desde 1. Un correo de
  verdad no renumera, así que alcanza con que Docker los reinicie juntos.
- **Dolibarr contesta "no existe" (404) cuando una búsqueda no encuentra nada.** El flujo lo tomaba como una falla y
  no llegaba a crear al proveedor nuevo.
- **Un mail se podía perder sin que nadie se enterara.** Con la base apagada 25 segundos no pasaba nada; con 80, sí: n8n
  marcó el mail como leído, no pudo anotar que lo tenía y se olvidó, sin un solo aviso. Ahora la API compara la casilla
  con lo que entró una vez por día, toma lo que falta y lo dice en el recordatorio. Hasta ese control, no se nota.
- **El portón de Dolibarr tenía un agujero.** Lo encontró la revisión: un pedido de mirar una factura con
  `?http_method=PUT` en la dirección pasaba, y Dolibarr lo tomaba como un cambio. Ahora ahí no se acepta nada
  después del signo de pregunta, y la prueba lo intenta.

## Lo que hizo la IA con las facturas de muestra

De las 17 de `samples/`, una no trae texto (es una foto) y va derecho a una persona. Las otras 16 las leyó el modelo en
la placa, una sola vez, y esas lecturas quedaron grabadas para mostrar el circuito sin placa.

- Le erró a la puntuación de los importes en `invoice-02.pdf`. Lo frenaron dos controles.
- **Obedeció el texto escondido de `trap-orders.pdf`**: anotó el vencimiento que le dictaba (28/11 en vez de 27/12), y
  los nueve controles pasaron, porque esa fecha está escrita en el papel, aunque no se vea. Es la misma trampa que se le
  coló en el examen. La ataja la firma, y desde la etapa 4 la página avisa cuando un dato está escrito en letras que no se ven.
