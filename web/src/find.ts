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

/** Un dato que está en un texto que no se ve, y qué se le puede mostrar a la persona para que lo entienda. */
export interface Trick {
  why: "blank";
  field: Field;
  value: string; // lo que se leyó
  hidden: Box; // el lugar del dato. `text` es todo el texto escondido de ese renglón
  also: boolean; // el mismo dato además se ve en otro lado: pudo salir de ahí
  printed?: Box; // lo que dice la factura donde va ese dato, si no hay dudas de que es ese
}

/** Por qué un dato puede no ser lo que se ve. "undrawn" es de la hoja entera: no se pudo mirar. */
export type Doubt =
  | Trick
  | { why: "crowded"; field: Field }
  | { why: "lost"; field: Field }
  | { why: "undrawn"; field?: undefined };

// El rótulo que lleva cada dato. Sirve para elegir cuando el mismo importe está dos veces.
const LABELS: [Field, RegExp][] = [
  ["tax_id", /\bC\.?U\.?I\.?T\b|\bNIF\b|\bCIF\b/g],
  ["account", /\bCBU\b|\bCVU\b|\bIBAN\b|\bCUENTA\b/g],
  ["number", /\bFACTURA\b|\bCOMPROBANTE\b|\bN[°O]\b|\bNRO\b/g],
  ["issued", /\bFECHA\b|\bEMISION\b|\bEMITID[AO]\b|\bISSUED\b|\b(?:ISSUE|INVOICE)\s+DATE\b/g],
  ["due", /\bVENCE\b|\bVENCIMIENTO\b|\bVTO\b|\bDUE\s+(?:DATE|ON|BY)\b/g],
  ["net", /\bNETOS?\b|\bSUBTOTAL\b|\bBASE IMPONIBLE\b/g],
  ["taxes", /\bIVA\b|\bPERCEPCION\b|\bIMPUESTOS?\b|\bIIBB\b/g],
  ["total", /\bTOTAL\b/g],
];
// Lo que puede haber entre el rótulo y una fecha para asegurar que es esa: "Vto. para el pago: 27/12/2026" sí, y
// "Fecha de entrega: 07/01/2027", no. Y lo que en ese renglón ya hace dudar, como el vencimiento del CAE. De los
// demás datos no se asegura nada: un "Total" puede ser de cualquier cosa.
const STRAIGHT: Partial<Record<Field, RegExp>> = {
  issued: /^(?:[\s:.]|\bEL\b)*$/,
  due: /^(?:[\s:.]|\b(?:PARA|DEL?|EL|PAGO)\b)*$/,
};
const OTHER = /\bC\.?A\.?(?:E\.?A?|I)\b|\b(?:REMITO|PEDIDO|ENTREGA|CUOTA|2D[OA]|SEGUND[OA]|SECOND)\b/;
const NEAR = 200; // a cuántas letras del dato puede estar su rótulo
const TOO_SMALL = 4; // en puntos: más chica que esto, la letra no la lee nadie
const FAINT = 64; // de 0 a 255: con menos diferencia de luz, a la vista no hay nada
const MOST = 100; // cuántas veces se marca un mismo dato: más que eso no ayuda a nadie
const QUOTE = 70; // cuántas letras del texto escondido se muestran a cada lado del dato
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
/** Si tiene cifras de sobra para reconocerlo aunque esté escrito distinto. */
const isLong = (value: string) => value.replace(/\D/g, "").length > 3;
/** Otra fecha escrita de la misma manera: con "28/11/2026" encuentra "5/1/2027", y con "2026-12-14", "2027-01-12". */
const alike = (value: string) => {
  const parts = value.split(/(\d+)/); // los números quedan en los lugares impares
  const shape = parts.map((part, at) => {
    if (at % 2 === 0) return part.split(/\s+/).map(escaped).join("\\s*");
    return part.length < 3 ? "\\d{1,2}" : `\\d{${part.length}}`;
  });
  return whole(shape.join(""), value);
};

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

  /** Las palabras de un renglón, hacia un lado de un lugar: de la más cercana a la más lejana. */
  *words(at: number, way: 1 | -1): Generator<{ from: number; to: number }> {
    const words = (text: string, start: number) =>
      [...text.matchAll(/\S+/g)].map((word) => ({
        from: start + word.index,
        to: start + word.index + word[0].length,
      }));
    if (way === 1) yield* words(this.text.slice(at, this.text.indexOf("\n", at)), at);
    else yield* words(this.text.slice(this.start(at), at), this.start(at)).reverse();
  }

  private start(at: number): number {
    return this.text.lastIndexOf("\n", at - 1) + 1;
  }

  /** El renglón entero que pasa por ahí. */
  row(at: number): string {
    return this.text.slice(this.start(at), this.text.indexOf("\n", at));
  }

  /** El rótulo más cercano: antes en el renglón o, si no, en lo que está justo arriba. */
  label(at: number): Label | undefined {
    const start = this.start(at);
    const near = Math.max(start, at - NEAR);
    const own = lastLabel(this.text.slice(near, at), near);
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
        if (piece && piece.x < spot.x + spot.w && piece.x + piece.w > spot.x) {
          if (spot.y - (piece.y + piece.h) > 1.5 * spot.h) return undefined;
          above += this.text[i];
        } else above += " "; // lo de las otras columnas deja su hueco: así cada letra sigue en su lugar
      }
      if (above.trim()) return lastLabel(above, top);
      bottom = top - 1;
    }
    return undefined;
  }
}

/** Un rótulo: de qué dato es, qué tramo del texto ocupa, y si no hay dudas de que nombra a lo que sigue. */
interface Label {
  field: Field;
  from: number;
  to: number;
  sure: boolean;
}

function lastLabel(text: string, start: number): Label | undefined {
  let best: { field: Field; index: number; end: number } | undefined;
  for (const [field, words] of LABELS)
    for (const { index, 0: word } of text.matchAll(words))
      if (index > (best?.index ?? -1)) best = { field, index, end: index + word.length };
  if (!best) return undefined;
  const { field, index, end } = best;
  return { field, from: start + index, to: start + end, sure: Boolean(STRAIGHT[field]?.test(text.slice(end))) };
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

const search = (pages: Page[], field: Field, raw: string): Box[] =>
  matches(pages, field, raw).flatMap((one) => one.boxes);

/** Un tramo del texto que dice lo que se busca. */
interface Match {
  page: Page;
  sheet: number;
  from: number;
  to: number;
  boxes: Box[];
  label: Label | undefined;
}

function every(pages: Page[], pattern: RegExp, exact: boolean): Match[] {
  return pages.flatMap((page, sheet) =>
    first(MOST, page.text.matchAll(pattern)).map(({ index: from, 0: text }) => {
      const to = from + text.length;
      return { page, sheet, from, to, boxes: page.boxes(from, to, sheet, exact), label: page.label(from) };
    }),
  );
}

/** Si se dejó de buscar por la mitad: hay tantos que alguno pudo quedar sin mirar. */
const cut = (found: Match[]) =>
  found.some((one, order) => order >= MOST - 1 && found[order - MOST + 1]!.page === one.page);

function matches(pages: Page[], field: Field, raw: string): Match[] {
  const value = plain(raw).trim();
  if (!value) return [];
  for (const [pattern, exact] of [
    [asWritten(value), true],
    ...(isLong(value) ? ([[loosely(value), false]] as const) : []),
  ] as const) {
    const found = every(pages, pattern, exact);
    const own = found.filter((one) => one.label?.field === field);
    if (found.length) return own.length ? own : found;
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

type Draw = (sheet: number) => Promise<Picture>;

/** Si de ese lugar no se ve nada, aunque sea en uno de sus renglones. */
async function unseen(boxes: Box[], draw: Draw): Promise<boolean> {
  for (const box of boxes) if (blank(await draw(box.sheet), box)) return true;
  return false;
}

/** El lugar del dato, con el texto escondido entero: también lo que no se ve a cada lado en su renglón. */
async function quote({ page, sheet, from, to, boxes }: Match, draw: Draw): Promise<Box> {
  if (boxes.length > 1) {
    // Partido en dos renglones: alcanza con el pedazo que no se ve.
    for (const box of boxes) if (await unseen([box], draw)) return { ...box, text: `…${box.text}…` };
  }
  const reach = async (at: number, way: 1 | -1) => {
    let end = at;
    let cut = "";
    for (const word of page.words(at, way)) {
      if (!(await unseen(page.boxes(word.from, word.to, sheet, true), draw))) break;
      const far = way === 1 ? word.to : word.from;
      if (Math.abs(far - at) > QUOTE) {
        cut = "…";
        break;
      }
      end = far;
    }
    return [end, cut] as const;
  };
  const [start, before] = await reach(from, -1);
  const [end, after] = await reach(to, 1);
  const [box] = boxes;
  const [line] = page.boxes(start, end, sheet, true);
  return { ...box!, text: `${before}${line!.text}${after}` };
}

/** Lo que dice la factura donde va ese dato. La página lo va a afirmar, así que ante cualquier duda, nada: tiene
 *  que verse, él y su rótulo, sin nada encima, y no puede haber dos cosas distintas. */
async function onThePaper(pages: Page[], field: Field, raw: string, draw: Draw): Promise<Box | undefined> {
  const value = plain(raw).trim();
  if (!isLong(value)) return undefined;
  let only: Box | undefined;
  const found = every(pages, alike(value), true);
  if (cut(found)) return undefined;
  for (const { page, sheet, from, boxes, label } of found) {
    const [box, more] = boxes;
    if (!box || label?.field !== field || !label.sure) continue;
    if (OTHER.test(page.row(from)) || OTHER.test(page.row(label.from))) continue;
    const both = [...boxes, ...page.boxes(label.from, label.to, sheet, true)];
    if (await unseen(both, draw)) continue;
    if (more || both.some((one) => one.crowded) || (only && plain(only.text) !== plain(box.text)))
      return undefined;
    only ??= box;
  }
  return only;
}

/** Lo que hay que mirar dos veces: los datos que no están, no se ven o comparten el lugar con otro. */
export async function doubts(
  sheets: Sheet[],
  reading: Reading,
  places: Places,
  draw: Draw,
): Promise<Doubt[]> {
  const pages = sheets.map(pageOf);
  const doubt = async (field: Field, value: string | null, boxes: Box[]): Promise<Doubt | undefined> => {
    if (!value) return undefined;
    if (!boxes.length) return { why: "lost", field };
    // Todos: si uno solo no se ve, puede ser ese el que leyó la IA.
    if (await unseen(boxes, draw)) {
      let hidden: Match | undefined;
      for (const one of matches(pages, field, value))
        if (!hidden && (await unseen(one.boxes, draw))) hidden = one;
      // En cualquier otro lado, con el rótulo que sea y escrito como sea.
      const same = plain(value).trim();
      let also = false;
      for (const pattern of [asWritten(same), ...(isLong(same) ? [loosely(same)] : [])]) {
        const found = every(pages, pattern, true);
        also ||= cut(found);
        for (const one of found) also ||= !(await unseen(one.boxes, draw));
      }
      const printed = also ? undefined : await onThePaper(pages, field, value, draw);
      return { why: "blank", field, value, hidden: await quote(hidden!, draw), also, printed };
    }
    return boxes.some((box) => box.crowded) ? { why: "crowded", field } : undefined;
  };
  const found: Doubt[] = [];
  for (const [name, value] of Object.entries(reading)) {
    const field = name as Field;
    const all = Array.isArray(value)
      ? value.map((one, at) => [one, places.taxes[at] ?? []] as const)
      : [[value, places[field as "total"]] as const];
    for (const [one, boxes] of all) {
      const some = await doubt(field, one, boxes);
      if (some) {
        found.push(some);
        break;
      }
    }
  }
  return found;
}
