// Lo que contesta la API (invoices/app.py), con los mismos nombres.

/** En el orden de la ficha: quién la manda, qué factura es, y cuánto. */
export const FIELDS = [
  "supplier", "tax_id", "account", "number", "issued", "due", "currency", "net", "taxes", "total",
] as const;
export type Field = (typeof FIELDS)[number];
/** El nombre de la casilla de un dato. Los impuestos pueden ser varios: `at` dice cuál. */
export const inputOf = (field: Field, at = 0) => `f-${field}${at ? `-${at}` : ""}`;

/** Lo que se leyó del papel, tal como está escrito. */
export type Reading = Record<Exclude<Field, "taxes">, string | null> & { taxes: string[] };
/** Solo los datos que cambió la persona. */
export type Values = Partial<Reading>;

export type State = "received" | "waiting" | "approved" | "rejected" | "loaded";

export interface Check {
  rule: string;
  ok: boolean;
  facts: Record<string, unknown>;
  why: string | null; // en inglés. Es, además, el que se compara al firmar
  why_es: string | null;
  fields: Field[];
}

export interface Blocked {
  reason: string;
  case?: string;
  field?: string;
}

export interface Trial {
  checks: Check[];
  blocked: Blocked | null;
}

export interface Row {
  id: number;
  state: State;
  arrived: string;
  sender: string;
  subject: string;
  file_name: string;
  supplier: string | null;
  number: string | null;
  total: string | null;
  problem: string | null;
  reasons: string[];
  reasons_es: string[];
}

export interface Event {
  at: string;
  who: string;
  what: string;
  facts: Record<string, unknown>;
}

export interface Final {
  supplier_id: number;
  number: string;
  issued: string;
  due: string | null;
  net: string;
  taxes: string[];
  total: string;
  currency: string;
  account: string | null;
}

export interface Invoice extends Row {
  version: number;
  read_by: string | null;
  reading: Reading | null;
  checks: Check[];
  final: Final | null;
  erp_id: number | null;
  history: Event[];
}

export interface Desk {
  reviewers: string[];
  reader: string;
}

export interface Supplier {
  id: number;
  name: string;
  tax_id: string;
  currency: string;
  account: string | null;
  direct_debit: boolean;
}

export interface NewSupplier {
  by: string;
  name: string;
  tax_id: string;
  currency: string;
  account: string | null;
}
