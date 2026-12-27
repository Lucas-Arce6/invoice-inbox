const PATIENCE = 20_000; // en milisegundos
const LOOK = 500;

/** Hay dibujos que no terminan nunca: después de un rato se da por perdido.
 *
 *  Con la pestaña escondida el navegador no dibuja, así que ese tiempo no cuenta: si no, una factura
 *  abierta de fondo ya estaría perdida al ir a mirarla. */
export function soon<T>(work: Promise<T>, away = () => document.hidden): Promise<T> {
  return new Promise((done, fail) => {
    let left = PATIENCE;
    const timer = setInterval(() => {
      if (!away()) left -= LOOK;
      if (left > 0) return;
      clearInterval(timer);
      fail(new Error("too slow"));
    }, LOOK);
    work.then(done, fail).finally(() => clearInterval(timer));
  });
}
