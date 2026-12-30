// Lo que la persona va escribiendo, y si ya puede firmar.

import type { Doubt } from "./find";
import type { Blocked, Field, Invoice, Reading, Trial, Values } from "./types";
import { type Words, sentence } from "./words";

/** El formulario: lo mismo que una lectura, pero sin nulos, porque una casilla vacía es un texto. */
export type Form = Record<Exclude<Field, "taxes">, string> & { taxes: string[] };

export interface Draft {
  form: Form;
  sure: Record<string, string>; // lo que marcó que ya miró, con el motivo que decía: vale solo para ese
}

/** Algo que hay que mirar antes de firmar. Lo que está `locked` no se arregla diciendo que está bien. */
export interface Issue {
  key: string;
  text: string;
  why: string; // el motivo en inglés: no cambia con el idioma, así una tilde sigue valiendo
  fields: Field[];
  locked: boolean;
  facts: Record<string, unknown>;
}

export function formOf(reading: Reading | null): Form {
  const text = (value: string | null | undefined) => value ?? "";
  return {
    supplier: text(reading?.supplier),
    tax_id: text(reading?.tax_id),
    number: text(reading?.number),
    issued: text(reading?.issued),
    due: text(reading?.due),
    net: text(reading?.net),
    taxes: reading?.taxes.length ? [...reading.taxes] : [""],
    total: text(reading?.total),
    currency: text(reading?.currency),
    account: text(reading?.account),
  };
}

export const draftOf = (reading: Reading | null): Draft => ({ form: formOf(reading), sure: {} });

const tidy = (raw: string) => raw.trim().replace(/\s+/g, " ");

/** Lo que dice el formulario ahora, como una lectura. */
export function readingOf(form: Form): Reading {
  const entries = Object.entries(form).map(([field, value]) => [
    field,
    Array.isArray(value) ? value.map(tidy).filter(Boolean) : tidy(value) || null,
  ]);
  return Object.fromEntries(entries) as Reading;
}

/** Solo lo que cambió la persona: es lo que se manda, y lo que queda en el historial. */
export function changes(reading: Reading | null, form: Form): Values {
  const now = readingOf(form);
  const before = readingOf(formOf(reading));
  return Object.fromEntries(
    Object.entries(now).filter(
      ([field, value]) => JSON.stringify(value) !== JSON.stringify(before[field as Field]),
    ),
  );
}

const UNSEEN = "unseen ";
const LOCKS: Record<string, string> = { repeated: "not_seen", unknown_supplier: "supplier" };

/** Los controles que no pasaron y, además, lo que la página no pudo ver en el papel. `typed` es lo que cambió la
 *  persona: eso no lo leyó la IA. */
export function issues(trial: Trial, doubts: Doubt[], words: Words, typed: Values = {}): Issue[] {
  const locked = trial.blocked && LOCKS[trial.blocked.reason];
  const failed = trial.checks
    .filter((check) => !check.ok)
    .map((check) => ({
      key: check.rule,
      text: sentence(words.why(check) ?? check.rule),
      why: check.why ?? "",
      fields: check.fields,
      locked: check.rule === locked,
      facts: check.facts,
    }));
  // Que no está en el papel ya lo dice el control: no hace falta decirlo dos veces.
  const absent = failed.find((issue) => issue.key === "in_the_text")?.fields ?? [];
  const unseen = doubts
    .filter(({ why, field }) => why !== "lost" || !absent.includes(field))
    .map((doubt) => ({
      key: `${UNSEEN}${doubt.field ?? "paper"}`,
      text: words.doubt(doubt, doubt.field && doubt.field in typed),
      why: doubt.why,
      fields: doubt.field ? [doubt.field] : [],
      locked: false,
      facts: {},
    }));
  return [...unseen, ...failed];
}

export const ticked = (issue: Issue, sure: Draft["sure"]) => sure[issue.key] === issue.why;

/** Qué falta para poder firmar, dicho en palabras. Null: se puede. */
export function missing(
  open: Issue[],
  blocked: Blocked | null,
  sure: Draft["sure"],
  by: string,
  words: Words,
): string | null {
  if (blocked) {
    const mixed = open.some((issue) => issue.locked && issue.facts.why === "mismatch");
    if (mixed) return words.mismatch;
    return words.blocked(blocked.reason, blocked.field as Field | undefined);
  }
  if (open.some((issue) => !ticked(issue, sure))) return words.tick;
  return by ? null : words.whoSigns;
}

/** Lo que asume quien firma: cada control con el motivo que leyó, y lo que no se pudo ver. */
export function taken(open: Issue[], sure: Draft["sure"]) {
  const mine = open.filter((issue) => ticked(issue, sure));
  const checks = mine.filter((issue) => !issue.key.startsWith(UNSEEN));
  return {
    confirmed: checks.map((issue) => issue.key),
    read: Object.fromEntries(checks.map((issue) => [issue.key, issue.why])),
    unseen: mine.filter((issue) => !checks.includes(issue)).map(({ key }) => key.slice(UNSEEN.length)),
  };
}

export const isDone = (state: Invoice["state"]) => state !== "waiting" && state !== "received";

/** Qué factura pide la dirección. En la demo va después del "#", porque no hay quien atienda. */
export function idIn(address: string): number | null {
  const match = /(?:^|#)\/invoices\/(\d{1,9})\/?$/.exec(address);
  return match ? Number(match[1]) : null;
}

/** Cuál se abre después: la que sigue en la lista entre las que esperan, y si no, la primera. */
export function nextOf(rows: { id: number; state: Invoice["state"] }[], id: number): number | null {
  const at = rows.findIndex((row) => row.id === id);
  const waiting = [...rows.slice(at + 1), ...rows.slice(0, Math.max(at, 0))].filter(
    (row) => row.state === "waiting" && row.id !== id,
  );
  return waiting[0]?.id ?? null;
}
