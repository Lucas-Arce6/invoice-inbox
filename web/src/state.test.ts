import { expect, test } from "vitest";
import { asThePaperSays } from "./InvoicePage";
import type { Box, Doubt } from "./find";
import { INVOICE, checks } from "./sample";
import { changes, formOf, idIn, issues, missing, nextOf, taken } from "./state";
import { WORDS } from "./words";

const EN = WORDS.en;

const { reading } = INVOICE;
const form = formOf(reading);
const sum = { rule: "adds_up", fields: ["total" as const] };

test("se manda solo lo que se cambió, y no los espacios de más", () => {
  expect(changes(reading, form)).toEqual({});
  expect(changes(reading, { ...form, total: "  121.000,00 " })).toEqual({});
  expect(changes(reading, { ...form, total: "99,00" })).toEqual({ total: "99,00" });
  expect(changes(reading, { ...form, number: " " })).toEqual({ number: null });
  expect(changes(reading, { ...form, taxes: ["21.000,00", ""] })).toEqual({});
  expect(changes(reading, { ...form, taxes: [""] })).toEqual({ taxes: [] });
  expect(changes(null, { ...formOf(null), due: "1/1/2027" })).toEqual({ due: "1/1/2027" });
});

test("cada cosa para mirar se marca por separado, y falta decir quién firma", () => {
  const trial = { checks: checks(sum, { rule: "dates" }), blocked: null };
  const hidden = { sheet: 0, x: 0, y: 0, w: 9, h: 9, text: "", exact: true, size: 9, turn: 0, crowded: false } as const;
  const doubts: Doubt[] = [{ why: "blank", field: "due", value: "1/1/2027", hidden, also: false }];
  const open = issues(trial, doubts, EN);
  // Lo que escribió la persona no lo leyó la IA.
  expect(open[0]!.text).toContain("The AI read");
  expect(issues(trial, doubts, EN, { due: "1/1/2027" })[0]!.text).not.toContain("AI");
  expect(open.map((issue) => issue.key)).toEqual(["unseen due", "adds_up", "dates"]);
  const some = { "unseen due": "blank", adds_up: "adds_up failed" };
  expect(missing(open, null, some, "Ana", EN)).toBe(EN.tick);
  expect(missing(open, null, { ...some, dates: "another reason" }, "Ana", EN)).toBe(EN.tick);
  const all = { ...some, dates: "dates failed" };
  expect(missing(open, null, all, "", EN)).toBe(EN.whoSigns);
  expect(missing(open, null, all, "Ana", EN)).toBeNull();
  // A la API, los controles con el motivo que se leyó, y aparte lo que no se pudo ver. Una tilde vieja no va.
  expect(taken(open, { ...all, supplier: "old" })).toEqual({
    confirmed: ["adds_up", "dates"],
    read: { adds_up: "adds_up failed", dates: "dates failed" },
    unseen: ["due"],
  });
});

test("lo que la página no pudo mirar se dice, sin repetir lo que ya dijo un control", () => {
  const bad = { rule: "in_the_text", fields: ["total" as const] };
  const trial = { checks: checks(bad), blocked: null };
  const open = issues(trial, [{ why: "lost", field: "total" }, { why: "lost", field: "due" }], EN);
  expect(open.map((issue) => issue.key)).toEqual(["unseen due", "in_the_text"]);
  const [blind] = issues({ checks: checks(), blocked: null }, [{ why: "undrawn" }], EN);
  expect(blind).toMatchObject({ key: "unseen paper", fields: [], locked: false });
  expect(taken([blind!], { "unseen paper": "undrawn" }).unseen).toEqual(["paper"]);
});

test("lo que traba la firma no se arregla marcando", () => {
  const cases = [
    [{ reason: "repeated", case: "1" }, "not_seen", {}, "only be rejected"],
    [{ reason: "unknown_supplier" }, "supplier", { why: "unknown" }, "Add the supplier"],
    [{ reason: "unknown_supplier" }, "supplier", { why: "mismatch" }, "Correct the supplier"],
    [{ reason: "cannot_use", field: "due" }, "dates", {}, "Correct the due date"],
  ] as const;
  for (const [blocked, rule, facts, says] of cases) {
    const open = issues({ checks: checks({ rule, facts }), blocked }, [], EN);
    expect(missing(open, blocked, { [rule]: `${rule} failed` }, "Ana", EN)).toContain(says);
    expect(open[0]!.locked).toBe(blocked.reason !== "cannot_use");
  }
});

test("copiar del papel cambia solo lo que está escrito distinto", () => {
  const box = (text: string, exact: boolean): Box => ({
    sheet: 0, x: 0, y: 0, w: 9, h: 9, text, exact, size: 9, turn: 0, crowded: false,
  });
  const places = { net: [box("100,000.00", false)], total: [box("121.000,00", true)] };
  const copied = asThePaperSays(
    { ...form, taxes: ["", "21.000,00"] }, // una casilla vacía no corre a las demás
    (field) => places[field as "net"] ?? [],
    [[box("21,000.00", false)]],
  );
  expect(copied).toEqual({ ...form, net: "100,000.00", taxes: ["", "21,000.00"] });
});

test("qué factura pide la dirección", () => {
  expect(idIn("/invoices/12")).toBe(12);
  expect(idIn("#/invoices/12/")).toBe(12);
  for (const other of ["/", "/invoices", "/invoices/x", "/invoices/1/pdf", "/invoices/-1", ""])
    expect(idIn(other)).toBeNull();
});

test("la siguiente es la que sigue en la lista, y al final vuelve al principio", () => {
  const rows = [
    { id: 9, state: "waiting" as const },
    { id: 8, state: "loaded" as const },
    { id: 7, state: "approved" as const },
    { id: 6, state: "waiting" as const },
  ];
  expect(nextOf(rows, 7)).toBe(6);
  expect(nextOf(rows, 6)).toBe(9);
  expect(nextOf(rows, 99)).toBe(9);
  expect(nextOf(rows.slice(1, 3), 7)).toBeNull();
});
