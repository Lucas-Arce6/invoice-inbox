// El papel: la hoja dibujada, los datos marcados, lo dudoso rodeado en rojo y el sello.

import { useEffect, useState } from "react";
import type { Box, Sheet as Page } from "./find";
import { useWords } from "./lang";
import { type Field, FIELDS } from "./types";

type Kind = "signed" | "rejected";

export interface SheetProps {
  sheets: Page[];
  urls: Record<number, string>;
  failed: boolean;
  link: string;
  number: number; // qué hoja se muestra
  turn: (number: number) => void;
  spots: (field: Field) => Box[];
  selected: Field;
  doubted: Field[];
  pick: (field: Field) => void;
  stamp?: { kind: Kind; who: string };
}

const NARROW = "(max-width: 899px)";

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
  const { sheets, urls, failed, link, number, turn, spots, selected, doubted, pick, stamp } = props;
  const words = useWords();
  const narrow = useNarrow();
  const [whole, setWhole] = useState(false);
  const page = sheets[number];
  if (failed)
    return (
      <div className="sheet none">
        <p>{words.broken}</p>
        <a className="plain" href={link} target="_blank" rel="noreferrer">
          {words.openPdf}
        </a>
      </div>
    );
  if (!page) return <div className="sheet none">{words.openingPdf}</div>;

  const here = (field: Field) => spots(field).filter((box) => box.sheet === number);
  const target = here(selected)[0];
  const close = narrow && !whole && target && !stamp;
  const view = close ? near(target, page) : { x: 0, y: 0, w: page.width, h: page.height };
  const part = (size: number, all: number) => `${(100 * size) / all}%`;
  const url = urls[number];
  return (
    <div className="sheet">
      <div className="paper" style={{ aspectRatio: view.w / view.h }}>
        {url && (
          <img
            src={url}
            decoding="sync"
            alt={words.page(number + 1)}
            style={{
              width: part(page.width, view.w),
              left: part(-view.x, view.w),
              top: part(-view.y, view.h),
            }}
          />
        )}
        <svg viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`} aria-hidden="true">
        {FIELDS.flatMap((field) =>
          here(field).map((box, order) => (
            <g key={`${field} ${order}`} className="spot" onClick={() => pick(field)}>
              <title>{words.labels[field]}</title>
              <rect className={field === selected ? "hit on" : "hit"} {...around(box, 3)} />
              {doubted.includes(field) && <path className="pencil" d={ring(box)} />}
            </g>
          )),
        )}
        {stamp && <Stamp {...stamp} page={page} />}
        </svg>
      </div>
      <div className="tools">
        {sheets.length > 1 && (
          <span className="pages">
            <button type="button" disabled={number === 0} onClick={() => turn(number - 1)}>
              {words.previousPage}
            </button>
            {words.pageOf(number + 1, sheets.length)}
            <button
              type="button"
              disabled={number === sheets.length - 1}
              onClick={() => turn(number + 1)}
            >
              {words.nextPage}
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

const around = (box: Box, room: number) => ({
  x: box.x - room,
  y: box.y - room,
  width: box.w + 2 * room,
  height: box.h + 2 * room,
});

/** En el celular, el pedazo de hoja que rodea al dato: si no, la letra no se lee. */
export function near(box: Box, page: Page) {
  const w = Math.min(340, page.width);
  const h = Math.min(176, page.height);
  const fit = (middle: number, size: number, all: number) =>
    Math.round(Math.max(0, Math.min(all - size, middle - size / 2)));
  return {
    x: fit(box.x + box.w / 2, w, page.width),
    y: fit(box.y + box.h / 2, h, page.height),
    w,
    h,
  };
}

/** Un círculo a lápiz: da una vuelta y un poco más, y no cierra justo. */
export function ring(box: Box): string {
  const [x, y, w, h] = [box.x - 9, box.y - 5, box.w + 18, box.h + 10];
  const [right, bottom, middle] = [x + w, y + h, y + h / 2];
  const points = [
    [x + w * 0.22, y + 2],
    [x - 5, y + 3], [x - 6, bottom - 1], [x + w * 0.35, bottom + 1],
    [right + 8, bottom - 2], [right + 3, middle - 1],
    [x + w * 0.6, y - 5], [x + w * 0.12, y + 4],
  ].map((point) => point.map((n) => n!.toFixed(1)).join(" "));
  const [start, a, b, c, d, e, f, g] = points;
  return `M${start}C${a} ${b} ${c}S${d} ${e}S${f} ${g}`;
}

function Stamp({ kind, who, page }: { kind: Kind; who: string; page: Page }) {
  const words = useWords();
  const [x, y] = [page.width / 2, page.height * 0.66];
  return (
    <g className={`stamp ${kind}`} transform={`rotate(-9 ${x} ${y})`}>
      <g className="ink">
        <rect x={x - 145} y={y - 48} width="290" height="96" rx="3" />
        <text x={x} y={y} fontSize="40">
          {words.stamp[kind]}
        </text>
        <text x={x} y={y + 30} fontSize="18">
          {words.by(who)}
        </text>
      </g>
    </g>
  );
}
