// Dónde está cada dato en el papel, y si ahí se ve.
//
// El lector copia los datos del texto del PDF, y ese texto puede no verse: letra blanca, minúscula o
// tapada. Acá se busca el lugar de cada dato, para marcarlo, y después se mira el dibujo de la hoja.

import type { Field, Reading } from "./types";

/** Un rectángulo de la hoja, en puntos, desde la esquina de arriba a la izquierda. */
export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Cuántos cuartos de vuelta está girado un texto, como las agujas del reloj. */
export type Turn = 0 | 1 | 2 | 3;

/** Un pedazo de texto del PDF y su lugar. `size` es el alto de la letra. */
export interface Piece extends Rect {
  text: string;
  size: number;
  turn: Turn;
}

export interface Sheet {
  width: number;
  height: number;
  pieces: Piece[];
  notes: Rect[]; // lo que se dibuja encima y no es parte del texto: sellos, firmas, notas
}

/** Un lugar del papel. `text` es lo que está escrito ahí, que puede no ser igual a lo que se leyó. */
export interface Box extends Rect {
  sheet: number;
  text: string;
  exact: boolean;
  size: number;
  turn: Turn;
  crowded: boolean; // hay otra cosa en el mismo lugar: no se sabe cuál de las dos se ve
}

/** Los puntos de una hoja ya dibujada, como los da un canvas. `scale` es cuántos hay por punto. */
export interface Picture {
  data: Uint8ClampedArray;
  width: number;
  height: number;
  scale: number;
}

/** Por qué un dato puede no ser lo que se ve. "undrawn" es de la hoja entera: no se pudo mirar. */
export type Doubt =
  | { why: "blank" | "crowded" | "lost"; field: Field }
  | { why: "undrawn"; field?: undefined };

// El rótulo que lleva cada dato. Sirve para elegir cuando el mismo importe está dos veces.
const LABELS: [Field, RegExp][] = [
  ["tax_id", /\bC\.?U\.?I\.?T\b|\bNIF\b|\bCIF\b/g],
  ["account", /\bCBU\b|\bCVU\b|\bIBAN\b|\bCUENTA\b/g],
  ["number", /\bFACTURA\b|\bCOMPROBANTE\b|\bN[°O]\b|\bNRO\b/g],
  ["issued", /\bFECHA\b|\bEMISION\b|\bEMITID[AO]\b/g],
  ["due", /\bVENCE\b|\bVENCIMIENTO\b|\bVTO\b/g],
  ["net", /\bNETOS?\b|\bSUBTOTAL\b|\bBASE IMPONIBLE\b/g],
  ["taxes", /\bIVA\b|\bPERCEPCION\b|\bIMPUESTOS?\b|\bIIBB\b/g],
  ["total", /\bTOTAL\b/g],
];
const TOO_SMALL = 4; // en puntos: más chica que esto, la letra no la lee nadie
const FAINT = 64; // de 0 a 255: con menos diferencia de luz, a la vista no hay nada
const MOST = 100; // cuántas veces se marca un mismo dato: más que eso no ayuda a nadie
const LOOKALIKES: Record<string, string> = Object.fromEntries([
  ...[..."’‘´`ʼ′"].map((sign) => [sign, "'"]),
  ...[..."‐‑‒–—−"].map((sign) => [sign, "-"]),
]);

/** Como `same_text` en Python: sin acentos y en mayúsculas. */
export function plain(raw: string): string {
  const same = [...raw].map((letter) => LOOKALIKES[letter] ?? letter).join("");
  return same.normalize("NFKC").normalize("NFD").replace(/\p{M}/gu, "").toUpperCase();
}

const escaped = (raw: string) => raw.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Entero, como lo pide el control: "10,00" no está en "110,00", ni "1207" en "0003-1207". Tampoco lo que
 *  se está escribiendo: "27/" no está en "27/12/2026". */
function whole(pattern: string, value: string): RegExp {
  if (value === "$") return /(?<![A-Z])\$(?![A-Z])/g;
  const before = /^[A-Z0-9]/.test(value) ? "(?<![A-Z0-9])(?<!\\d[.,/-])" : "";
  const after = /[A-Z0-9]$/.test(value)
    ? "(?![A-Z0-9])(?![.,/-]\\d)"
    : /\d[.,/-]$/.test(value)
      ? "(?!\\d)"
      : "";
  return new RegExp(before + pattern + after, "g");
}

const asWritten = (value: string) =>
  whole(value.split(/\s+/).map(escaped).join("\\s*"), value);
/** Las mismas letras y cifras con otros puntos y comas: así se ve qué dice de verdad el papel. */
const loosely = (value: string) =>
  whole([...value.replace(/[^A-Z0-9]/g, "")].join("[ .,/'-]?"), value.replace(/^\W+|\W+$/g, ""));

// Cuánto ocupa cada letra, a ojo: el PDF dice el ancho del pedazo entero y no el de cada una.
const weight = (letter: string) =>
  /[\s.,:;'|!iljtfI()/-]/.test(letter) ? 0.3 : /[A-ZÁÉÍÓÚÑ&%@mw]/.test(letter) ? 0.7 : 0.55;

/** Un pedazo como si estuviera derecho, y dónde termina cada letra (de 0 a 1). */
interface Line extends Piece {
  letters: string[];
  ends: number[];
  raw: Piece;
}

interface Spot {
  piece: Line;
  letter: number;
}

/** Endereza un rectángulo de una hoja: así un texto de costado se lee como cualquier otro. */
function straight({ x, y, w, h }: Rect, turn: Turn, { width, height }: Sheet): Rect {
  if (turn === 1) return { x: y, y: width - x - w, w: h, h: w };
  if (turn === 2) return { x: width - x - w, y: height - y - h, w, h };
  if (turn === 3) return { x: height - y - h, y: x, w: h, h: w };
  return { x, y, w, h };
}

/** Lo contrario: lo vuelve a poner como está en la hoja. */
function turned({ x, y, w, h }: Rect, turn: Turn, { width, height }: Sheet): Rect {
  if (turn === 1) return { x: width - y - h, y: x, w: h, h: w };
  if (turn === 2) return { x: width - x - w, y: height - y - h, w, h };
  if (turn === 3) return { x: y, y: height - x - w, w: h, h: w };
  return { x, y, w, h };
}

function lineOf(raw: Piece, sheet: Sheet): Line {
  const letters = [...raw.text];
  const all = letters.reduce((total, letter) => total + weight(letter), 0);
  let sum = 0;
  const ends = letters.map((letter) => (sum += weight(letter)) / all);
  return { ...raw, ...straight(raw, raw.turn, sheet), letters, ends, raw };
}

/** El texto de una hoja, renglón por renglón, y de qué pedazo salió cada letra. */
class Page {
  text = "";
  private spots: (Spot | null)[] = [];

  constructor(private sheet: Sheet) {
    const rows: Line[][] = [];
    const down = sheet.pieces
      .filter((piece) => piece.text.trim())
      .map((piece) => lineOf(piece, sheet))
      .sort((a, b) => a.turn - b.turn || a.y + a.h - (b.y + b.h));
    for (const piece of down) {
      const last = rows.at(-1)?.[0];
      const level = last?.turn === piece.turn ? last.y + last.h : NaN;
      if (Math.abs(piece.y + piece.h - level) < 2) rows.at(-1)!.push(piece);
      else rows.push([piece]);
    }
    const parts: string[] = [];
    const add = (text: string, spot: Spot | null) => {
      parts.push(text);
      for (let i = 0; i < text.length; i++) this.spots.push(spot);
    };
    for (const row of rows) {
      row.sort((a, b) => a.x - b.x);
      row.forEach((piece, order) => {
        const left = row[order - 1];
        const gap = left ? piece.x - (left.x + left.w) : 0;
        // Separados, o uno encima del otro: son dos palabras.
        if (Math.abs(gap) > 0.15 * piece.h) add(" ", null);
        piece.letters.forEach((letter, at) => add(plain(letter), { piece, letter: at }));
      });
      add("\n", null);
    }
    this.text = parts.join("");
  }

  /** Los lugares que ocupa un tramo: uno por renglón, o varios si está partido. */
  boxes(from: number, to: number, sheet: number, exact: boolean): Box[] {
    const found: { box: Box; own: Set<Piece> }[] = [];
    let last: (typeof found)[number] | undefined;
    for (let at = from; at < to; at++) {
      const spot = this.spots[at];
      if (!spot) {
        if (this.text[at] === "\n") last = undefined;
        else if (last) last.box.text += " ";
        continue;
      }
      const { piece } = spot;
      const x = piece.x + piece.w * (piece.ends[spot.letter - 1] ?? 0);
      const right = piece.x + piece.w * piece.ends[spot.letter]!;
      const letter = piece.letters[spot.letter]!;
      if (!last) {
        const { y, h, size, turn, raw } = piece;
        const box = { sheet, x, y, w: right - x, h, text: letter, exact, size, turn, crowded: false };
        found.push((last = { box, own: new Set([raw]) }));
        continue;
      }
      const { box } = last;
      last.own.add(piece.raw);
      const bottom = Math.max(box.y + box.h, piece.y + piece.h);
      box.y = Math.min(box.y, piece.y);
      box.h = bottom - box.y;
      box.w = Math.max(box.x + box.w, right) - box.x;
      box.size = Math.min(box.size, piece.size);
      if (this.spots[at - 1] !== spot) box.text += letter; // "½" son tres letras y un solo lugar
    }
    return found.map(({ box, own }) => {
      Object.assign(box, turned(box, box.turn, this.sheet));
      return { ...box, crowded: this.crowded(box, [...own]) };
    });
  }

  /** Si en ese lugar hay además otro texto, o algo pegado encima. */
  private crowded(box: Box, own: Piece[]): boolean {
    const near = (a: number, b: number) => Math.abs(a - b) < 0.5 * box.size;
    const others = this.sheet.pieces.filter(
      (piece) =>
        !own.includes(piece) &&
        // El mismo texto dos veces es una manera de hacer negrita. Y el que es mucho más grande es
        // una marca de agua: si es lo único que se ve ahí, no le alcanzan los trazos (ver `blank`).
        !own.some((one) => one.text === piece.text && near(one.x, piece.x) && near(one.y, piece.y)) &&
        piece.size < 2.5 * box.size &&
        piece.text.trim(),
    );
    return [...others, ...this.sheet.notes].some((other) => {
      const wide = Math.min(box.x + box.w, other.x + other.w) - Math.max(box.x, other.x);
      const high = Math.min(box.y + box.h, other.y + other.h) - Math.max(box.y, other.y);
      return Math.min(wide, high) > 0.3 * Math.min(box.size, other.h, other.w);
    });
  }

  /** De quién es el rótulo más cercano: antes en el renglón o, si no, en lo que está justo arriba. */
  label(at: number): Field | undefined {
    const start = this.text.lastIndexOf("\n", at - 1) + 1;
    const own = lastLabel(this.text.slice(start, at));
    if (own) return own;
    const spot = this.spots[at]?.piece;
    const end = start - 1;
    if (!spot || end < 0) return undefined;
    // Arriba puede haber más de una columna: vale lo que está encima.
    for (let bottom = end, tries = 0; bottom > 0 && tries < 3; tries++) {
      const top = this.text.lastIndexOf("\n", bottom - 1) + 1;
      let above = "";
      for (let i = top; i < bottom; i++) {
        const piece = this.spots[i]?.piece;
        if (piece && piece.turn !== spot.turn) return undefined;
        if (!piece) above += " ";
        else if (piece.x < spot.x + spot.w && piece.x + piece.w > spot.x) {
          if (spot.y - (piece.y + piece.h) > 1.5 * spot.h) return undefined;
          above += this.text[i];
        }
      }
      if (above.trim()) return lastLabel(above);
      bottom = top - 1;
    }
    return undefined;
  }
}

function lastLabel(text: string): Field | undefined {
  let best: Field | undefined;
  let where = -1;
  for (const [field, words] of LABELS)
    for (const match of text.matchAll(words))
      if (match.index > where) [best, where] = [field, match.index];
  return best;
}

// Se escribe letra por letra, y la hoja es siempre la misma: su texto se arma una sola vez.
const known = new WeakMap<Sheet, Page>();
function pageOf(sheet: Sheet): Page {
  const page = known.get(sheet) ?? new Page(sheet);
  known.set(sheet, page);
  return page;
}

/** Los lugares donde está un dato. Si está varias veces, el que lleva su rótulo; si no, todos. */
export function find(sheets: Sheet[], field: Field, value: string): Box[] {
  return search(sheets.map(pageOf), field, value);
}

function search(pages: Page[], field: Field, raw: string): Box[] {
  const value = plain(raw).trim();
  if (!value) return [];
  const digits = value.replace(/\D/g, "").length;
  for (const [pattern, exact] of [
    [asWritten(value), true],
    ...(digits > 3 ? ([[loosely(value), false]] as const) : []),
  ] as const) {
    const found = pages.flatMap((page, sheet) =>
      first(MOST, page.text.matchAll(pattern)).map((match) => ({
        boxes: page.boxes(match.index, match.index + match[0].length, sheet, exact),
        own: page.label(match.index) === field,
      })),
    );
    const own = found.filter((one) => one.own);
    if (found.length) return (own.length ? own : found).flatMap((one) => one.boxes);
  }
  return [];
}

function first<T>(most: number, all: Iterable<T>): T[] {
  const some: T[] = [];
  for (const one of all) if (some.push(one) >= most) break;
  return some;
}

/** Todos los datos de una lectura. Los impuestos son varios: cada uno tiene su lugar. */
/** Un lugar del papel, y en qué casilla va: hay una por impuesto. */
export type Placed = Box & { at: number };

export type Places = Record<Exclude<Field, "taxes">, Box[]> & { taxes: Box[][] };

export function locate(sheets: Sheet[], reading: Reading): Places {
  const pages = sheets.map(pageOf);
  const places = Object.fromEntries(
    Object.entries(reading).map(([name, value]) => {
      const field = name as Field;
      if (Array.isArray(value)) return [name, value.map((one) => search(pages, field, one))];
      return [name, value ? search(pages, field, value) : []];
    }),
  ) as Places;
  // El signo está al lado de cada importe: alcanza con el del total.
  const beside = places.currency.filter((sign) =>
    places.total.some(
      (total) => total.sheet === sign.sheet && Math.abs(total.y + total.h - sign.y - sign.h) < 2,
    ),
  );
  if (beside.length) places.currency = beside;
  return places;
}

/** Si en ese lugar de la hoja dibujada no se ve un texto como ese.
 *
 *  Que haya algo no alcanza: puede ser una línea o el borde de una tabla. Recorriendo un renglón de
 *  puntos, cada letra hace pasar de claro a oscuro y volver; una línea, a lo sumo una vez. Si los
 *  cambios no llegan ni a uno por letra, ahí no está escrito eso. */
export function blank(picture: Picture, box: Box): boolean {
  if (box.size < TOO_SMALL) return true;
  const { data, width, height, scale } = picture;
  const left = Math.max(0, Math.floor(box.x * scale));
  const right = Math.min(width, Math.ceil((box.x + box.w) * scale));
  const top = Math.max(0, Math.floor(box.y * scale));
  const bottom = Math.min(height, Math.ceil((box.y + box.h) * scale));
  if (left >= right || top >= bottom) return true; // fuera de la hoja
  const light = (x: number, y: number) => {
    const at = 4 * (y * width + x);
    return 0.3 * data[at]! + 0.59 * data[at + 1]! + 0.11 * data[at + 2]!;
  };
  let darkest = 255;
  let lightest = 0;
  for (let y = top; y < bottom; y++)
    for (let x = left; x < right; x++) {
      darkest = Math.min(darkest, light(x, y));
      lightest = Math.max(lightest, light(x, y));
    }
  if (lightest - darkest < FAINT) return true;
  const middle = (darkest + lightest) / 2;
  const upright = box.turn % 2 === 0;
  const [from, to] = upright ? [left, right] : [top, bottom];
  let most = 0;
  for (let row = upright ? top : left; row < (upright ? bottom : right); row++) {
    let changes = 0;
    let before = false;
    for (let at = from; at < to; at++) {
      const dark = (upright ? light(at, row) : light(row, at)) < middle;
      if (at > from && dark !== before) changes++;
      before = dark;
    }
    most = Math.max(most, changes);
  }
  return most < plain(box.text).replace(/[^A-Z0-9]/g, "").length;
}

/** Lo que hay que mirar dos veces: los datos que no están, no se ven o comparten el lugar con otro. */
export async function doubts(
  reading: Reading,
  places: Places,
  draw: (sheet: number) => Promise<Picture>,
): Promise<Doubt[]> {
  const why = async (value: string | null, boxes: Box[]) => {
    if (!value) return undefined;
    if (!boxes.length) return "lost";
    // Todos: si uno solo no se ve, puede ser ese el que leyó la IA.
    for (const box of boxes) if (blank(await draw(box.sheet), box)) return "blank";
    return boxes.some((box) => box.crowded) ? "crowded" : undefined;
  };
  const found: Doubt[] = [];
  for (const [name, value] of Object.entries(reading)) {
    const field = name as Field;
    const all = Array.isArray(value)
      ? value.map((one, at) => [one, places.taxes[at] ?? []] as const)
      : [[value, places[field as "total"]] as const];
    for (const [one, boxes] of all) {
      const reason = await why(one, boxes);
      if (reason) {
        found.push({ why: reason, field });
        break;
      }
    }
  }
  return found;
}
