// Una factura para los tests, como la contesta la API.

import type { Check, Invoice } from "./types";

const RULES = [
  "one_invoice", "complete", "in_the_text", "adds_up", "dates", "supplier", "not_seen", "account",
  "limit",
];

/** Los nueve controles: los que se nombran, sin pasar. */
export const checks = (...failed: Partial<Check>[]): Check[] =>
  RULES.map((rule) => {
    const bad = failed.find((one) => one.rule === rule);
    const base = { rule, ok: !bad, facts: {}, why: bad ? `${rule} failed` : null, why_es: bad ? `${rule} falló` : null, fields: [] };
    return { ...base, ...bad };
  });

export const INVOICE: Invoice = {
  id: 7,
  state: "waiting",
  arrived: "2026-12-21T12:00:00Z",
  sender: "billing@supplier.test",
  subject: "Your invoice",
  file_name: "invoice.pdf",
  supplier: "Papelera del Sur",
  number: "0003-00001207",
  total: "121.000,00",
  problem: null,
  reasons: [],
  reasons_es: [],
  version: 1,
  read_by: "ai",
  reading: {
    supplier: "Papelera del Sur",
    tax_id: "30-00000001-5",
    number: "0003-00001207",
    issued: "01/12/2026",
    due: null,
    net: "100.000,00",
    taxes: ["21.000,00"],
    total: "121.000,00",
    currency: "$",
    account: null,
  },
  checks: checks(),
  final: null,
  erp_id: null,
  history: [
    { at: "2026-12-21T12:00:00Z", who: "n8n", what: "received", facts: { file: "invoice.pdf" } },
    { at: "2026-12-21T12:00:05Z", who: "ai", what: "read", facts: {} },
  ],
};
