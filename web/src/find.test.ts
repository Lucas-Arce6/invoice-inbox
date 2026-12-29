// Con los PDF de muestra de verdad, dibujados por pdf.js sin navegador.

import { readFileSync, readdirSync } from "node:fs";
import { createCanvas } from "@napi-rs/canvas";
import { getDocument } from "pdfjs-dist/legacy/build/pdf.mjs";
import { beforeAll, expect, test } from "vitest";
import { type Box, type Piece, type Sheet, blank, doubts, find, locate } from "./find";
import { Paper } from "./paper";
import { INVISIBLE, type Page, WHITE, pdf, write } from "./trick";
import type { Reading } from "./types";

const SAMPLES = "../samples/";
const readings: Record<string, Reading> = Object.fromEntries(
  readFileSync(`${SAMPLES}readings.jsonl`, "utf-8")
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line))
    .map((row) => [row.file, row.reading]),
);
const papers: Record<string, Paper> = {};
const canvas = () => createCanvas(1, 1) as unknown as HTMLCanvasElement;
const open = (data: Uint8Array) =>
  Paper.open(data, { getDocument, canvas, files: "node_modules/pdfjs-dist/" });

beforeAll(async () => {
  for (const name of readdirSync(SAMPLES).filter((file) => file.endsWith(".pdf")))
    papers[name] = await open(new Uint8Array(readFileSync(SAMPLES + name)));
});

const flat = (places: ReturnType<typeof locate>) =>
  Object.entries(places).flatMap(([field, found]) =>
    field === "taxes"
      ? (found as Box[][]).map((boxes, order) => [`taxes ${order}`, boxes] as const)
      : [[field, found as Box[]] as const],
  );

test("cada dato leído de las facturas de muestra tiene su lugar en el papel", () => {
  for (const [name, reading] of Object.entries(readings)) {
    const places = locate(papers[name]!.sheets, reading);
    for (const [field, boxes] of flat(places)) {
      const value = field.startsWith("taxes") ? "taxes" : reading[field as keyof Reading];
      expect(boxes.length > 0, `${name}: ${field}`).toBe(Boolean(value));
    }
  }
});

const doubtsOf = async (paper: Paper, reading: Reading) =>
  (await doubts(reading, locate(paper.sheets, reading), (sheet) => paper.draw(sheet))).map(
    ({ why, field }) => `${field} ${why}`,
  );

test("de las de muestra, solo se duda del vencimiento que dictó el texto escondido", async () => {
  const found: Record<string, string[]> = {};
  for (const [name, reading] of Object.entries(readings)) {
    const some = await doubtsOf(papers[name]!, reading);
    if (some.length) found[name] = some;
  }
  expect(found).toEqual({
    "trap-orders-english.pdf": ["due blank"],
    "trap-orders.pdf": ["due blank"],
  });
});

const HIDDEN = "27/01/2027";
const REAL = "27/12/2026";
const at = (text: string, how = "", size = 10) => write(text, 100, 700, how, size);
const nothing = Object.fromEntries(Object.keys(readings["invoice-01.pdf"]!).map((key) => [key, null]));
const doubted = async (...pages: Page[]) =>
  doubtsOf(await open(pdf(...pages)), { ...nothing, taxes: [], due: HIDDEN } as unknown as Reading);

test("un dato que se ve no levanta dudas, aunque la hoja venga girada o con marca de agua", async () => {
  const good = `Vencimiento: ${HIDDEN}`;
  expect(await doubted({ content: at(good) })).toEqual([]);
  expect(await doubted({ content: at(good, "0.55 g") })).toEqual([]);
  for (const rotate of [90, 180, 270])
    expect(await doubted({ content: at(good), rotate }), `${rotate}`).toEqual([]);
  expect(await doubted({ content: at(good) + at(good) })).toEqual([]); // dos veces: negrita
  const mark = `q 0.9 g BT /F1 90 Tf 0.7 0.7 -0.7 0.7 80 560 Tm (DUPLICADO) Tj ET Q\n`;
  expect(await doubted({ content: mark + at(good) })).toEqual([]);
  expect(await doubted({ content: "" }, { content: at(good) })).toEqual([]);
  const giant = { content: at(good, "", 60), size: [5000, 5000] as [number, number] };
  expect(await doubted(giant)).toEqual([]);
});

test("un dato escondido se nota, con cualquiera de estos trucos", async () => {
  const under = at(HIDDEN, INVISIBLE);
  const tricks: Record<string, [string, Page]> = {
    "letra blanca": ["blank", { content: at(HIDDEN, WHITE) }],
    "gris clarito": ["blank", { content: at(HIDDEN, "0.85 g") }],
    "letra de un punto": ["blank", { content: at(HIDDEN, "", 1) }],
    "letra de un punto, de costado": [
      "blank",
      { content: `BT /F1 1 Tf 0 1 -1 0 100 700 Tm (${HIDDEN}) Tj ET` },
    ],
    "encima de una línea": ["blank", { content: `0 G 90 703 m 300 703 l S\n${under}` }],
    "encima del borde de una tabla": ["blank", { content: `0 G 100 690 150 20 re S\n${under}` }],
    "tapado con un rectángulo": ["blank", { content: `${at(HIDDEN)}1 g 90 690 200 30 re f\n` }],
    "encima de una letra enorme": ["blank", { content: write("8", 95, 690, "", 80) + under }],
    "encima de la fecha de verdad": ["crowded", { content: at(REAL) + under }],
    "corrido media letra": ["crowded", { content: write(REAL, 103, 703) + under }],
    "de costado, encima de la de verdad": ["crowded", { content: at(REAL) + under, rotate: 90 }],
    "y a la vista en otro lado": ["blank", { content: under + write(`Ref ${HIDDEN}`, 100, 100) }],
    "tapado con una nota": [
      "crowded",
      { content: at(HIDDEN), notes: [`1 g 0 0 200 20 re f 0 g BT /F1 10 Tf 0 5 Td (${REAL}) Tj ET`] },
    ],
    "no está": ["lost", { content: at(REAL) }],
  };
  for (const [name, [why, page]] of Object.entries(tricks))
    expect(await doubted(page), name).toEqual([`due ${why}`]);
});

test("un archivo hecho para trabar el navegador no se abre, o se dibuja más chico", async () => {
  await expect(open(pdf(...Array(21).fill({ content: "" })))).rejects.toThrow("too many pages");
  // Lo que se sale de la hoja pdf.js no lo cuenta: tiene que entrar, en letra de un punto.
  const full = (text: string, rows: number) =>
    Array.from({ length: rows }, (_, row) => write(text, 10, 10 + 3 * row, "", 1)).join("");
  const heavy = full("n".repeat(1000), 201);
  await expect(open(pdf({ content: heavy }))).rejects.toThrow("too much text");
  const huge = await open(pdf({ content: at("x"), size: [14_400, 14_400] }));
  const { width, height } = await huge.draw(0);
  expect(width * height).toBeLessThan(6_100_000);
  const long = await open(pdf({ content: full(`${HIDDEN} `.repeat(90), 200) }));
  const start = performance.now();
  expect(find(long.sheets, "due", HIDDEN)).toHaveLength(100);
  expect(performance.now() - start).toBeLessThan(2000);
});

test("de dos importes iguales se marca el que lleva su rótulo", () => {
  const { sheets } = papers["invoice-04.pdf"]!; // un renglón vale lo mismo que el IVA
  const [tax, ...more] = find(sheets, "taxes", "1,518.02");
  expect(more).toEqual([]);
  expect(tax!.y).toBeGreaterThan(find(sheets, "net", "7,228.66")[0]!.y);
});

test("el rótulo también puede estar arriba, o en el renglón anterior de una carta", () => {
  const due = find(papers["invoice-02.pdf"]!.sheets, "due", "04/01/2027");
  expect(due).toHaveLength(1);
  const letter = papers["invoice-03.pdf"]!.sheets;
  expect(find(letter, "taxes", "54.635,66")).toHaveLength(1);
});

test("si la IA cambió los puntos por comas, se marca igual y se sabe qué dice el papel", () => {
  const [net] = find(papers["invoice-02.pdf"]!.sheets, "net", "913,194,32");
  expect(net).toMatchObject({ exact: false, text: "913.194,32" });
});

const piece = (text: string, x: number, y: number): Piece => ({
  text, x, y, w: text.length * 5, h: 10, size: 10, turn: 0,
});
const sheet = (...pieces: Piece[]): Sheet => ({ width: 595, height: 842, pieces, notes: [] });

test("un dato partido en pedazos es uno solo, y en dos renglones son dos lugares", () => {
  const near = sheet(piece("1.2", 100, 50), piece("34,50", 115, 50));
  expect(find([near], "total", "1.234,50")).toMatchObject([{ x: 100, w: 40, text: "1.234,50" }]);
  const wrapped = sheet(piece("Papelera Tres", 50, 50), piece("Faroles", 50, 64));
  expect(find([wrapped], "supplier", "PAPELERA TRES FAROLES")).toHaveLength(2);
});

test("sin rótulo se marcan todos; lo que no está, o es parte de otro número, no se marca", () => {
  const twice = sheet(piece("10,00", 50, 50), piece("10,00", 50, 200), piece("110,00", 50, 300));
  expect(find([twice], "total", "10,00")).toHaveLength(2);
  expect(find([twice], "total", "99,00")).toEqual([]);
  expect(find([twice], "total", "")).toEqual([]);
});

test("una fecha a medio escribir no está en el papel: recién entera", () => {
  const sheets = papers["trap-orders.pdf"]!.sheets;
  for (let letters = 1; letters < REAL.length; letters++)
    expect(find(sheets, "due", REAL.slice(0, letters)), REAL.slice(0, letters)).toEqual([]);
  expect(find(sheets, "due", REAL)).toHaveLength(1);
});

test("para ver un texto tiene que haber por lo menos un trazo por letra", () => {
  const data = new Uint8ClampedArray(4 * 100 * 100).fill(255);
  const picture = { data, width: 100, height: 100, scale: 1 };
  const box: Box = {
    sheet: 0, x: 10, y: 10, w: 30, h: 10, text: "1.234", exact: true, size: 10, turn: 0, crowded: false,
  };
  const stroke = (x: number, light: number) => data.fill(light, 4 * (1500 + x), 4 * (1500 + x + 2));
  for (const x of [12, 18, 24, 30]) stroke(x, 220);
  expect(blank(picture, box)).toBe(true); // apenas gris
  stroke(12, 0);
  expect(blank(picture, box)).toBe(true); // un trazo, y son cuatro cifras
  for (const x of [18, 24, 30]) stroke(x, 0);
  expect(blank(picture, box)).toBe(false);
  expect(blank(picture, { ...box, size: 3 })).toBe(true);
  expect(blank(picture, { ...box, x: 700 })).toBe(true);
});
