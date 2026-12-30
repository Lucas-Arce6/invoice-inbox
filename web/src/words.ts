// Los textos de la página en el idioma elegido, y lo que se arma con ellos.

import { Refused } from "./api";
import type { Event, Field } from "./types";
import { EN, type Lang, type Words } from "./words.en";
import { ES } from "./words.es";

export type { Lang, Words };
export const WORDS: Record<Lang, Words> = { en: EN, es: ES };

/** Un motivo, como frase entera. */
export const sentence = (text: string) => `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;

/** Para mostrar: que una fecha o un número con guiones no quede partido en dos renglones. */
export const unbroken = (text: string) => text.replace(/(?<=\d-)(?=\d)/g, "\u2060");

/** Que la API no contestó, o se rompió. Es distinto de que contestó que no. */
export const isOffline = (error: unknown) => !(error instanceof Refused) || error.status >= 500;

export function explain(error: unknown, words: Words): string {
  if (!(error instanceof Refused) || isOffline(error)) return words.offline;
  return words.refused(error.reason, error.facts.field as Field | undefined);
}

/** Un renglón del historial, en palabras. */
export function told({ who, what, facts }: Event, words: Words): string {
  const say = words.told;
  const shown = (value: unknown): string =>
    (Array.isArray(value) ? value.join(" + ") : String(value ?? "")) || words.nothing;
  const name = (field: string) => (field in words.labels ? words.the(field as Field) : field);
  switch (what) {
    case "received":
      return say.received;
    case "read":
      return facts.problem ? say.unread : say.read(who);
    case "noticed":
      return say.noticed;
    case "approved": {
      const fixed = Object.entries((facts.fixed ?? {}) as Record<Field, { before: unknown; now: unknown }>);
      const sure = ((facts.confirmed ?? []) as string[]).map((rule) => words.rules[rule] ?? rule);
      const unseen = ((facts.unseen ?? []) as string[]).map((field) =>
        field === "paper" ? words.thePaper : name(field),
      );
      return [
        say.signed(words.signer(who)),
        ...fixed.map(([field, { before, now }]) =>
          say.fixed(words.labels[field as Field], shown(before), shown(now)),
        ),
        ...(sure.length ? [say.checked(sure.join(", "))] : []),
        ...(unseen.length ? [say.unseen(unseen.join(", "))] : []),
      ].join(" ");
    }
    case "rejected":
      return say.rejected(who, shown(facts.reason));
    case "loaded":
      return say.loaded(shown(facts.erp_id));
    case "load_refused":
      return say.different(shown(((facts.differs_in ?? []) as string[]).map(name)));
    case "n8n_did_not_answer":
      return say.silent;
  }
  return `${who}: ${what}`;
}

export const moment = (at: string, words: Words) =>
  new Date(at).toLocaleString(words.locale, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
