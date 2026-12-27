// Lo que dice la página, en inglés. Los motivos de cada control los escribe la API.

import type { Doubt } from "./find";
import type { Event, Field, Row } from "./types";

export const LABELS: Record<Field, string> = {
  supplier: "Supplier",
  tax_id: "Tax ID",
  number: "Number",
  issued: "Issued",
  due: "Due",
  net: "Net",
  taxes: "Tax",
  total: "Total",
  currency: "Currency",
  account: "Bank account",
};

const RULES: Record<string, string> = {
  one_invoice: "one invoice",
  complete: "all the data",
  in_the_text: "on the paper",
  adds_up: "the sum",
  dates: "the dates",
  supplier: "the supplier",
  not_seen: "not a repeat",
  account: "the bank account",
  limit: "the amount",
};

/** Cómo se nombra un dato en medio de una frase. */
const lower = (field: Field) =>
  ({ tax_id: "tax ID", number: "invoice number", issued: "issue date", due: "due date" })[
    field as "due"
  ] ?? LABELS[field].toLowerCase();

export const WORDS = {
  doubt: (why: Doubt["why"], field?: Field) => {
    const it = field ? lower(field) : "value";
    return {
      blank: `Nothing can be seen on the paper where this ${it} is written. It may come from hidden text.`,
      crowded: `Something else is written on the same spot as this ${it}. Compare it with what you see on the paper.`,
      lost: `This ${it} was not found on the paper. Look for it before you sign.`,
      undrawn:
        "The paper cannot be shown here, so nobody has looked for hidden text. Open the PDF and compare each value.",
    }[why];
  },
  tick: "Tick each point above once you have checked it, or correct it.",
  whoSigns: "Choose who signs.",
  looking: "Looking at the paper…",
  unchecked: "The checks have not been done with what is written now.",
  fillIn: "Fill in the form first.",
  mismatch: "Correct the supplier or the tax ID, or reject the invoice.",
  blocked: (reason: string, field?: Field) =>
    ({
      repeated: "This invoice arrived before, so it can only be rejected.",
      unknown_supplier: "Add the supplier before you sign.",
      cannot_use: field
        ? `Correct the ${lower(field)}: as it is written, it cannot be loaded.`
        : "One of the values cannot be loaded as it is written.",
    })[reason] ?? "It cannot be signed like this.",
  refused: (reason: string, field?: Field) =>
    ({
      not_found: "That invoice does not exist.",
      unknown_reviewer: "That person is not on the list of people who sign.",
      needs_a_reason: "Say why you reject it.",
      supplier_exists: "There is already a supplier with that tax ID.",
      unconfirmed: "Something new needs to be checked. Look at the points above.",
      not_recorded: "This demo is recorded, and that change is not in the recording.",
    })[reason] ?? WORDS.blocked(reason, field),
  offline: "The inbox does not answer. Nothing was saved.",
  gone: (row: Pick<Row, "state">, who: string) =>
    `${who} ${row.state === "rejected" ? "rejected" : "signed"} this invoice while you were looking at it. Your changes were not saved.`,
  passed: (good: number, all: number) =>
    good === all
      ? `All ${all} checks passed. It still needs your signature.`
      : `${good} of ${all} checks passed.`,
  passedBut: (all: number) => `All ${all} checks passed, but look at this.`,
  outcome: (row: Pick<Row, "state">, who: string, erp: number | null) =>
    ({
      approved: `Signed by ${who}. On its way to Dolibarr.`,
      loaded: `Signed by ${who}. It is in Dolibarr as draft ${erp}.`,
      rejected: `Rejected by ${who}. Nothing goes to Dolibarr.`,
    })[row.state as "approved"] ?? "",
  stamp: { approved: "SIGNED", loaded: "SIGNED", rejected: "REJECTED" } as Record<string, string>,
  states: {
    received: "Being read",
    approved: "On its way to Dolibarr",
    loaded: "In Dolibarr",
    rejected: "Rejected",
  } as Record<string, string>,
};

const shown = (value: unknown): string =>
  (Array.isArray(value) ? value.join(" + ") : String(value ?? "")) || "nothing";

/** Un renglón del historial, en palabras. */
export function told(event: Event): string {
  const { who, what, facts } = event;
  switch (what) {
    case "received":
      return "The email arrived.";
    case "read":
      return facts.problem ? "It could not be read." : `Read by ${readerName(who)}.`;
    case "noticed":
      return "The office was told by email.";
    case "approved": {
      const fixed = Object.entries((facts.fixed ?? {}) as Record<Field, { before: unknown; now: unknown }>);
      const sure = (facts.confirmed ?? []) as string[];
      const parts = [
        `${who} signed.`,
        ...fixed.map(
          ([field, { before, now }]) =>
            `${LABELS[field as Field]}: ${shown(before)} became ${shown(now)}.`,
        ),
      ];
      if (sure.length)
        parts.push(`Checked by hand: ${sure.map((rule) => RULES[rule] ?? rule).join(", ")}.`);
      const unseen = ((facts.unseen ?? []) as string[]).map((field) =>
        field === "paper" ? "the paper" : lower(field as Field),
      );
      if (unseen.length) parts.push(`Signed although the page could not see: ${unseen.join(", ")}.`);
      return parts.join(" ");
    }
    case "rejected":
      return `${who} rejected it: ${shown(facts.reason)}`;
    case "loaded":
      return `Loaded in Dolibarr as draft ${shown(facts.erp_id)}.`;
    case "load_refused":
      return `Dolibarr saved something different (${shown(facts.differs_in)}). A person has to look at it.`;
    case "n8n_did_not_answer":
      return "The program that loads it did not answer. It tries again every day.";
  }
  return `${who}: ${what}`;
}

export const readerName = (reader: string | null) =>
  ({ ai: "the AI", recorded: "the AI", rules: "the handwritten rules" })[reader ?? ""] ??
  (reader || "nobody");

export const moment = (at: string) =>
  new Date(at).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
