# Etapa 5: publicarlo (plan de implementación)

> **Para agentes:** ejecución nativa, como en las etapas anteriores, tarea por tarea y con tests primero. Los pasos
> usan casillas (`- [ ]`) para seguir el avance.

**Objetivo:** dejar el proyecto listo para que lo mire alguien de afuera: el repo, la demo en internet y un video corto
del circuito andando. Hacerlo público, **solo con el OK de Lucas**.

**Arquitectura:** nada corre en ningún servidor. La demo es la página fija de la etapa 4, y GitHub Pages la arma y la
publica en cada cambio de `main`. El video se graba con el circuito de verdad prendido en la compu.

**Spec:** `docs/diseno.md`

## Decisiones técnicas
- **El video muestra el circuito y no solo la página:** el mail que sale, n8n, el aviso, la firma y el borrador en
  Dolibarr. Eso es lo que la demo no puede mostrar.
- **En el video, la IA contesta lo que se grabó de ella** (`samples/readings.jsonl`), como cuando lo prende
  cualquiera que clone el repo. El README lo dice, y los rótulos no prometen otra cosa.
- **Se filma en fotos:** una por paso, con su duración. Las esperas quedan afuera, y el GIF pesa poco.
- **La demo dice de quién es y lleva al código.** Quien llega por un link no tiene otro contexto.
- **El signo menos** separado del importe, detrás o entre paréntesis pasaba como positivo. Se arregla antes de
  publicar. El examen no se vuelve a rendir: si las lecturas guardadas dan otra nota, se dice.

## Lo que más puede fallar sin que lo note una tarea (Review Focus)
1. **La demo anda acá y no en Pages,** que la sirve desde una carpeta (`/invoice-inbox/`) y no desde la raíz (tarea 2).
2. **Algo privado en el video:** una clave, un mail de verdad, una pestaña o una ruta de la compu (tarea 3).
3. **Un número distinto** entre el README, el examen y la demo (tarea 4).
4. **Algo que no va, en el historial o en los pull requests:** al abrir el repo se ve todo (tarea 5).

## Tareas

### Tarea 1: el signo menos (`invoices/checks.py`)
- [x] Tests que fallan (`test_p07_checks.py`): "- 121,00", "121,00-", "(121,00)", "- $ 121,00" y "(-) 121,00" no son 121. Un guion
  o un paréntesis que no es un signo no molesta. Implementar.
- [x] Práctica y examen guardado, corregidos otra vez: ninguna nota cambia. La grabación de la demo sale igual.

### Tarea 2: la demo, lista para Pages (`web/`, `.github/workflows/page.yml`)
- [x] Link al código en la franja de la demo, y la tarjeta que se ve al compartir el link.
- [x] Probarla servida desde una carpeta, en 1280 y en 390, abriéndola de cero varias veces.
- [x] El flujo de GitHub que la publica. Mientras el repo sea privado, no publica nada.
- [x] Una fecha a medio escribir ("27/") ya no cuenta como encontrada en el papel: el aviso rojo parpadeaba con cada
  letra. Se vio al filmar.

### Tarea 3: el video (`docs/media/circuit.gif`)
- [x] Grabar con el circuito prendido. Revisar cuadro por cuadro que no se vea nada privado.

### Tarea 4: README y documentos
- [x] README final: qué es y qué dio en los primeros renglones, sin "en construcción", con resumen en castellano.
- [x] `docs/` sin notas de cómo se organizó el trabajo en la compu. Las facturas dibujadas salen iguales en Linux:
  las 30 de práctica y las 60 del examen.

### Tarea 5: revisar el repo como si ya fuera público
- [ ] Claves, rutas y mails en todos los commits; textos de los pull requests; dependencias contra fallas conocidas.
- [ ] Revisión del agente `revisor`, arreglos y todos los tests. PR `etapa-5` en `invoice-inbox`.

### Tarea 6: publicar, con el OK de Lucas
- [ ] Merge, repo público, y alertas y bloqueo de claves. Borrar las ramas mergeadas.
- [ ] Prender Pages y correr `page` a mano: hacer público el repo no lo dispara. Probar la demo desde afuera.
