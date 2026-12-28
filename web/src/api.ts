// Los pedidos a la API. La página no decide nada: pregunta, muestra y manda la firma.

import type { Desk, Field, Invoice, NewSupplier, Row, Supplier, Trial, Values } from "./types";

/** La API contestó que no. `reason` es una palabra fija (ver `Refused` en invoices/desk.py). */
export class Refused extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
    readonly facts: Record<string, unknown> = {},
  ) {
    super(reason);
  }
}

export interface Signature {
  by: string;
  version: number;
  values: Values;
  confirmed: string[];
  read: Record<string, string>; // el motivo que se leyó en cada uno, en inglés aunque se lea en castellano
  unseen: string[]; // los datos que no se pudieron ver en el papel
}

export interface Api {
  desk(): Promise<Desk>;
  rows(): Promise<Row[]>;
  invoice(id: number): Promise<Invoice>;
  pdf(id: number): Promise<Uint8Array>;
  pdfLink(id: number): string;
  check(id: number, version: number, values: Values): Promise<Trial>;
  approve(id: number, signature: Signature): Promise<Invoice>;
  reject(id: number, by: string, version: number, reason: string): Promise<Invoice>;
  suppliers(): Promise<Supplier[]>;
  addSupplier(card: NewSupplier): Promise<void>;
  changeAccount(supplier: number, by: string, account: string): Promise<void>;
}

async function call(path: string, body?: object): Promise<Response> {
  const sent = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, sent);
  if (response.ok) return response;
  const { detail, ...facts } = await response.json().catch(() => ({ detail: "error" }));
  // Un dato con mala forma llega como una lista: [{loc: ["body", "values", "due"], msg}]
  if (Array.isArray(detail)) {
    const field = detail[0]?.loc?.[2] as Field | undefined;
    throw new Refused(response.status, "cannot_use", { field });
  }
  throw new Refused(response.status, String(detail), facts);
}

const json = async <T>(path: string, body?: object) => (await (await call(path, body)).json()) as T;

export const http: Api = {
  desk: () => json("/api/desk"),
  rows: () => json("/api/invoices"),
  invoice: (id) => json(`/api/invoices/${id}`),
  pdf: async (id) => new Uint8Array(await (await call(`/api/invoices/${id}/pdf`)).arrayBuffer()),
  pdfLink: (id) => `/api/invoices/${id}/pdf`,
  check: (id, version, values) => json(`/api/invoices/${id}/check`, { version, values }),
  approve: (id, signature) => json(`/api/invoices/${id}/approve`, signature),
  reject: (id, by, version, reason) =>
    json(`/api/invoices/${id}/reject`, { by, version, reason }),
  suppliers: () => json("/api/suppliers"),
  addSupplier: async (card) => void (await call("/api/suppliers", card)),
  changeAccount: async (supplier, by, account) =>
    void (await call(`/api/suppliers/${supplier}/account`, { by, account })),
};
