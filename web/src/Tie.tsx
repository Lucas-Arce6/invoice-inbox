// La línea de lápiz: une el dato elegido, donde está en el papel, con su casilla en la ficha.
//
// No calcula lugares: los mide de lo que ya está dibujado. Por eso sigue al papel cuando se corre y a la
// ficha cuando crece. Donde no puede ir (la ficha está abajo, el lugar no se ve), no hay línea.

import { type RefObject, useCallback, useEffect, useLayoutEffect, useState } from "react";

export function Tie(props: { folder: RefObject<HTMLElement | null>; name: string; bad: boolean }) {
  const { folder, name, bad } = props;
  const [lines, setLines] = useState("");
  const measure = useCallback(() => setLines(folder.current ? linesIn(folder.current) : ""), [folder]);
  useLayoutEffect(measure); // después de cada cambio de la página
  useEffect(() => {
    const watch = new ResizeObserver(measure);
    const listen = new MutationObserver(measure); // se abrió o se cerró algo que corrió las casillas
    if (folder.current) {
      watch.observe(folder.current);
      listen.observe(folder.current, { childList: true, subtree: true });
    }
    const how = { capture: true, passive: true }; // `capture`: también cuando se corre el papel adentro
    addEventListener("scroll", measure, how);
    return () => {
      watch.disconnect();
      listen.disconnect();
      removeEventListener("scroll", measure, how);
    };
  }, [folder, measure]);
  return (
    <svg className={bad ? "tie bad" : "tie"} aria-hidden="true">
      {lines && lines.split("|").map((line, order) => (
        <path key={`${name} ${order}`} d={line} pathLength={1} />
      ))}
    </svg>
  );
}

/** Las líneas que hay que dibujar, separadas por "|". Un texto se compara solo: si no cambió, no se redibuja. */
function linesIn(folder: HTMLElement): string {
  const paper = folder.querySelector(".paper")?.getBoundingClientRect();
  if (!paper) return "";
  const corner = folder.getBoundingClientRect();
  const labels = [...folder.querySelectorAll<HTMLLabelElement>(".row.sel label")];
  return labels.flatMap((label) => {
    // Por nombre y no por orden: un impuesto puede no estar en el papel, o estar dos veces.
    const spot = folder.querySelector(`.hit.on[data-input="${label.htmlFor}"]`);
    if (!spot) return [];
    const from = (spot.parentElement?.querySelector(".pencil") ?? spot).getBoundingClientRect();
    const to = label.getBoundingClientRect();
    const y = from.top + from.height / 2;
    if (to.left < paper.right || y < paper.top + 6 || y > paper.bottom - 6) return [];
    return [curve(from.right - corner.left, y - corner.top, to.left - 7 - corner.left, to.top + to.height / 2 - corner.top)];
  }).join("|");
}

/** Un trazo a mano: sale derecho, dobla en el medio y llega derecho. */
export function curve(x: number, y: number, toX: number, toY: number): string {
  const wide = toX - x;
  const points = [x, y, x + wide * 0.42, y + 5, toX - wide * 0.4, toY - 5, toX, toY];
  const [a, b, ...rest] = points.map((n) => n.toFixed(1));
  return `M${a} ${b}C${rest.join(" ")}`;
}
