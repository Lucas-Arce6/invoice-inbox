// El papel: la hoja dibujada, los datos marcados, lo dudoso rodeado con lápiz y el sello.
//
// La hoja nunca se achica para entrar: si es más alta que su lugar, se corre sola hasta el dato elegido.

import { useEffect, useRef, useState } from "react";
import type { Box, Doubt, Placed, Sheet as Page, Trick } from "./find";
import { useWords } from "./lang";
import { type Field, FIELDS, inputOf } from "./types";
import { unbroken } from "./words";

type Kind = "signed" | "rejected";

export interface SheetProps {
  sheets: Page[];
  urls: Record<number, string>;
  failed: boolean;
  link: string;
  number: number; // qué hoja se muestra
  turn: (number: number) => void;
  spots: (field: Field) => Placed[];
  selected: Field;
  doubted: Field[];
  doubts: Doubt[];
  pick: (field: Field, at: number) => void;
  stamp?: { kind: Kind; who: string };
}

const NARROW = "(max-width: 899px)";
const CLOSE = 340; // en un celular entra este ancho de la hoja, en puntos del PDF: así la letra se lee
const EDGE = 28; // lo que tiene que quedar libre alrededor del dato para darlo por visto, en píxeles
const ASIDE = 14; // lo que se aparta del texto escondido el cartel que dice qué dice: ahí va el círculo
const REACH = 230; // lo más alto que puede ser ese cartel, en puntos de la hoja
const STAMP = [0.64, 0.62] as const; // dónde cae el sello, a lo ancho y a lo alto de la hoja

export const isCalm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

function useNarrow() {
  const [narrow, setNarrow] = useState(() => globalThis.matchMedia?.(NARROW).matches ?? false);
  useEffect(() => {
    const query = matchMedia(NARROW);
    const look = () => setNarrow(query.matches);
    query.addEventListener("change", look);
    return () => query.removeEventListener("change", look);
  }, []);
  return narrow;
}

export function Sheet(props: SheetProps) {
  const { sheets, urls, failed, link, number, turn, spots, selected, doubted, doubts, pick, stamp } = props;
  const words = useWords();
  const narrow = useNarrow();
  const [whole, setWhole] = useState(false);
  const page = sheets[number];
  const url = urls[number]; // la hoja ya dibujada: antes de eso, una marca no señala nada
  const here = (field: Field) => (url ? spots(field).filter((box) => box.sheet === number) : []);
  // Mientras se escribe, el dato a medias no está en el papel: la hoja se queda donde estaba.
  const last = useRef<{ field: Field; box: Box }>(undefined);
  const found = here(selected)[0];
  if (found) last.current = { field: selected, box: found };
  const { field, box } = last.current ?? {};
  const target = field === selected && box?.sheet === number ? box : undefined;
  if (failed)
    return (
      <div className="sheet none">
        <p>{words.broken}</p>
        <a className="plain" href={link} target="_blank" rel="noreferrer">
          {words.openPdf}
        </a>
      </div>
    );
  if (!page || Object.keys(urls).length === 0) return <div className="sheet none">{words.openingPdf}</div>;

  const close = narrow && !whole && target !== undefined && !stamp;
  // De dónde salió el dato elegido, si salió de un texto escondido.
  const trick = doubts.find((one): one is Trick => one.why === "blank" && one.field === selected);
  const { hidden, printed } = (url && doubted.includes(selected) && trick) || {};
  let rings = 0; // los círculos se dibujan de a uno
  return (
    <div className={close ? "sheet close" : "sheet"}>
      <Paper key={number} page={page} close={close} target={stamp && url ? stampOn(page) : target}>
        {url && <img src={url} decoding="sync" alt={words.page(number + 1)} />}
        <svg viewBox={`0 0 ${page.width} ${page.height}`} aria-hidden="true">
          {printed?.sheet === number && <rect className="printed" {...around(printed, 3)} />}
          {FIELDS.flatMap((field) =>
            here(field).map((box, order) => (
              <g key={`${field} ${order}`} className="spot" onClick={() => pick(field, box.at)}>
                <title>{words.labels[field]}</title>
                <rect
                  className={field === selected ? "hit on" : "hit"}
                  data-input={inputOf(field, box.at)}
                  {...around(box, 3)}
                />
                {doubted.includes(field) && (
                  <path
                    className="pencil"
                    d={ring(box)}
                    pathLength={1}
                    style={{ animationDelay: `${120 * rings++}ms` }}
                  />
                )}
              </g>
            )),
          )}
          {stamp && url && <Stamp {...stamp} page={page} />}
        </svg>
        {hidden?.sheet === number && <Hidden box={hidden} printed={printed} page={page} close={close} />}
      </Paper>
      <div className="tools">
        {sheets.length > 1 && (
          <span className="pages">
            <button
              type="button"
              aria-label={words.previousPage}
              disabled={number === 0}
              onClick={() => turn(number - 1)}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M15 5l-7 7 7 7" />
              </svg>
            </button>
            {words.pageOf(number + 1, sheets.length)}
            <button
              type="button"
              aria-label={words.nextPage}
              disabled={number === sheets.length - 1}
              onClick={() => turn(number + 1)}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M9 5l7 7-7 7" />
              </svg>
            </button>
          </span>
        )}
        {narrow && target && !stamp && (
          <button type="button" onClick={() => setWhole(!whole)}>
            {whole ? words.zoomIn : words.wholePage}
          </button>
        )}
        <a href={link} target="_blank" rel="noreferrer">
          {words.openPdf}
        </a>
      </div>
    </div>
  );
}

/** El lugar de la hoja. Cuando cambia el dato elegido, la hoja se corre hasta que se vea. */
function Paper(props: {
  page: Page;
  close: boolean;
  target: Pick<Box, "x" | "y" | "w" | "h"> | undefined;
  children: React.ReactNode;
}) {
  const { page, close, target } = props;
  const words = useWords();
  const frame = useRef<HTMLDivElement>(null);
  const settled = useRef(false); // la primera vez aparece ya corrida, sin moverse
  const [x, y] = target ? [target.x + target.w / 2, target.y + target.h / 2] : [null, null];
  useEffect(() => {
    const place = frame.current;
    if (!place || x === null || y === null) return;
    const scale = place.scrollWidth / page.width;
    const seen = y * scale - place.scrollTop;
    const hidden = seen < EDGE || seen > place.clientHeight - EDGE;
    if (close || hidden)
      place.scrollTo({
        left: x * scale - place.clientWidth / 2,
        top: y * scale - place.clientHeight / 2,
        behavior: settled.current && !isCalm() ? "smooth" : "instant",
      });
    settled.current = true;
  }, [x, y, page, close]);
  return (
    <div className="paper" ref={frame} role="region" aria-label={words.paperName} tabIndex={close ? -1 : 0}>
      <div
        className="page"
        style={{
          aspectRatio: page.width / page.height,
          width: close ? `${(100 * page.width) / Math.min(CLOSE, page.width)}%` : undefined,
        }}
      >
        {props.children}
      </div>
    </div>
  );
}

/** Lo que dice el texto escondido, en letra que se lee. Va pegado al círculo, del lado donde hay más hoja: así
 *  no tapa la línea que sale para la ficha. De cerca (en un celular) no hay línea, y va centrado. */
function Hidden(props: { box: Box; printed: Box | undefined; page: Page; close: boolean }) {
  const { box, printed, page, close } = props;
  const words = useWords();
  const down = (y: number) => `${(100 * y) / page.height}%`;
  const above = box.y > page.height / 2;
  // Si justo ahí está lo que dice la factura, va después: eso no se puede tapar.
  const far = printed?.sheet === box.sheet ? (above ? box.y - printed.y : printed.y - box.y) : 0;
  const next = printed && far > 0 && far < REACH ? printed : box;
  const place = above
    ? { bottom: down(page.height - next.y + ASIDE) }
    : { top: down(next.y + next.h + ASIDE) };
  const side = 100 - (100 * (box.x + (close ? box.w / 2 : box.w))) / page.width;
  const right = `clamp(8px, ${side}% - ${close ? "var(--wide) / 2" : "0px"}, 100% - var(--wide) - 8px)`;
  return (
    <p className="hidden" style={{ ...place, right }}>
      {words.hiddenText} <q>{unbroken(box.text)}</q>
    </p>
  );
}

const around = (box: Box, room: number) => ({
  x: box.x - room,
  y: box.y - room,
  width: box.w + 2 * room,
  height: box.h + 2 * room,
});

/** Un círculo a lápiz: da una vuelta y un poco más, y no cierra justo. */
export function ring(box: Box): string {
  const [x, y, w, h] = [box.x - 9, box.y - 5, box.w + 18, box.h + 10];
  const [right, bottom, middle] = [x + w, y + h, y + h / 2];
  const far = x - 5 - w * 0.09; // una curva no llega hasta donde apunta: cuanto más ancha, más lejos se apunta
  const points = [
    [x + w * 0.22, y + 2],
    [far, y + 3], [far, bottom - 1], [x + w * 0.35, bottom + 1],
    [right + 8, bottom - 2], [right + 3, middle - 1],
    [x + w * 0.6, y - 5], [x + w * 0.12, y + 4],
  ].map((point) => point.map((n) => n!.toFixed(1)).join(" "));
  const [start, a, b, c, d, e, f, g] = points;
  return `M${start}C${a} ${b} ${c}S${d} ${e}S${f} ${g}`;
}

const stampOn = (page: Page) => ({
  x: page.width * STAMP[0] - 145,
  y: page.height * STAMP[1] - 48,
  w: 290,
  h: 96,
});

function Stamp({ kind, who, page }: { kind: Kind; who: string; page: Page }) {
  const words = useWords();
  const place = stampOn(page);
  const [x, y] = [place.x + place.w / 2, place.y + place.h / 2];
  return (
    <g className={`stamp ${kind}`} transform={`rotate(-9 ${x} ${y})`}>
      <g className="ink">
        <rect x={place.x} y={place.y} width={place.w} height={place.h} rx="3" />
        <text x={x} y={y + 3} fontSize="42">
          {words.stamp[kind]}
        </text>
        <text x={x} y={y + 31} fontSize="18">
          {words.by(who)}
        </text>
      </g>
    </g>
  );
}
