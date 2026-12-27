import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { type FormProps, InvoiceForm } from "./InvoiceForm";
import { explain } from "./InvoicePage";
import { Refused } from "./api";
import { List } from "./List";
import { Sheet, near, ring } from "./Sheet";
import { INVOICE, checks } from "./sample";
import { draftOf, issues } from "./state";
import type { Box } from "./find";
import type { Check, Field, Invoice, State, Trial } from "./types";
import { WORDS, told } from "./words";

const nothing = () => {};

function form(one: Partial<Invoice> = {}, trial: Partial<Trial> = {}, more: Partial<FormProps> = {}) {
  const invoice = { ...INVOICE, ...one };
  const full = { checks: invoice.checks, blocked: null, ...trial };
  return renderToStaticMarkup(
    <InvoiceForm
      invoice={invoice}
      draft={draftOf(invoice.reading)}
      trial={full}
      issues={issues(full, [])}
      empty={false}
      looked
      busy={false}
      checked
      message={null}
      reviewers={["Ana", "Bruno"]}
      by="Ana"
      selected="total"
      onPaper={() => []}
      choose={nothing}
      select={nothing}
      write={nothing}
      settle={nothing}
      tick={nothing}
      retry={null}
      copyPaper={null}
      sign={nothing}
      reject={nothing}
      next={null}
      extra={() => null}
      openCase={nothing}
      {...more}
    />,
  );
}
const signable = (html: string) => {
  const button = /<button[^>]*>Sign<\/button>/.exec(html)?.[0];
  return button !== undefined && !button.includes("disabled");
};
const ticks = (html: string) => html.split('type="checkbox"').length - 1;
const failed = (...bad: Partial<Check>[]) => ({ checks: checks(...bad) });

test("con los nueve controles bien se puede firmar, pero falta la firma", () => {
  expect(form()).toContain("It still needs your signature");
  expect(signable(form())).toBe(true);
  expect(signable(form({}, {}, { by: "" }))).toBe(false);
  expect(signable(form({}, {}, { busy: true }))).toBe(false);
});

test("hasta no mirar si cada dato se ve en el papel, no se puede firmar", () => {
  const html = form({}, {}, { looked: false });
  expect(signable(html)).toBe(false);
  expect(html).toContain(WORDS.looking);
});

test("con algo escrito sin controlar no se puede firmar, pero sí rechazar", () => {
  const html = form({}, {}, { checked: false, message: "Not in the recording." });
  expect(signable(html)).toBe(false);
  expect(html).toContain(WORDS.unchecked);
  expect(html).toContain('<button type="button">Reject</button>');
  expect(html.indexOf("Not in the recording.")).toBeGreaterThan(html.indexOf('id="f-total"'));
});

test("cada control que no pasó tiene su casilla", () => {
  const html = form({}, failed({ rule: "adds_up" }, { rule: "dates" }));
  expect(ticks(html)).toBe(2);
  expect(html).toContain("7 of 9 checks passed");
  expect(signable(html)).toBe(false);
});

test("una tilde vale para el motivo que se leyó, y no para otro", () => {
  const trial = failed({ rule: "account", why: "it is not the account on file" });
  const signed = (why: string) => ({ draft: { ...draftOf(INVOICE.reading), sure: { account: why } } });
  expect(signable(form({}, trial, signed("it is not the account on file")))).toBe(true);
  const other = form({}, trial, signed("another reason"));
  expect(signable(other)).toBe(false);
  expect(other).not.toContain('checked=""');
});

test("cada casilla dice de qué motivo es, y lo que falta se anuncia", () => {
  const html = form({}, failed({ rule: "adds_up" }, { rule: "dates" }));
  const ids = [...html.matchAll(/<p id="([^"]+)">/g)].map((match) => match[1]);
  const said = [...html.matchAll(/type="checkbox" aria-describedby="([^"]+)"/g)].map((match) => match[1]);
  expect(new Set(ids).size).toBe(2);
  expect(said).toEqual(ids);
  expect(html).toMatch(/id="left" role="status"/);
});

test("si la API no contesta, se puede pedir de nuevo, y rechazar no queda trabado", () => {
  const html = form({}, {}, { checked: false, message: WORDS.offline, retry: nothing });
  expect(html).toContain(">Check again</button>");
  expect(html).toContain('<button type="button">Reject</button>');
  expect(form()).not.toContain("Check again");
});

test("una repetida solo se puede rechazar, y lleva a la primera", () => {
  const blocked = { reason: "repeated", case: "3" };
  const html = form({}, { ...failed({ rule: "not_seen" }), blocked });
  expect(html).toContain("Open the first one");
  expect(ticks(html)).toBe(0);
  expect(signable(html)).toBe(false);
  expect(html).toContain(">Reject</button>");
});

test("sin la ficha del proveedor no se firma", () => {
  const blocked = { reason: "unknown_supplier" };
  const bad = failed({ rule: "supplier", facts: { why: "unknown" } }, { rule: "account" });
  const html = form({}, { ...bad, blocked }, { extra: (issue) => issue.locked && <b>the card</b> });
  expect(html.split("the card")).toHaveLength(2);
  expect(signable(html)).toBe(false);
});

test("una que no se pudo leer dice por qué y deja escribir", () => {
  for (const reason of ["the PDF has a password", "the PDF is damaged"]) {
    const html = form(
      { reading: null, problem: "locked", reasons: [reason], supplier: null },
      {},
      { empty: true, issues: [] },
    );
    expect(html).toContain(reason.slice(5));
    expect(html).toContain(WORDS.fillIn);
    expect(html).toContain('id="f-supplier"');
    expect(html).toContain("invoice.pdf</h2>");
    expect(signable(html)).toBe(false);
  }
});

test("cada estado se dibuja, y lo decidido ya no se puede tocar", () => {
  const says: Record<State, string> = {
    received: "Being read",
    waiting: "All checks passed",
    approved: "On its way to Dolibarr",
    loaded: "In Dolibarr",
    rejected: "Rejected",
  };
  for (const state of Object.keys(says) as State[]) {
    const row = { ...INVOICE, state };
    const list = renderToStaticMarkup(
      <List rows={[row]} openId={7} link={(id) => `/invoices/${id}`} open={nothing} />,
    );
    expect(list).toContain(says[state]);
    const who = state === "rejected" ? "rejected" : "approved";
    const history = [...INVOICE.history, { at: INVOICE.arrived, who: "Bruno", what: who, facts: {} }];
    const html = form({ state, erp_id: 12, history });
    if (state === "waiting" || state === "received") continue;
    expect(html).toContain("by Bruno");
    expect(html).not.toContain("<input");
    expect(html).not.toContain(">Sign<");
  }
});

test("lo firmado se muestra entendido, y no como lo había leído la IA", () => {
  const final = {
    supplier_id: 1, number: "0003-00001207", issued: "2026-12-01", due: null, net: "100000.00",
    taxes: ["21000.00"], total: "121000.00", currency: "ARS", account: null,
  };
  const html = form({ state: "approved", final });
  expect(html).toContain("121000.00");
  expect(html).not.toContain("121.000,00");
});

test("nada de lo que escriba un desconocido se ejecuta", () => {
  const evil = '<script>alert(1)</script><img src=x onerror="alert(1)">';
  const reading = { ...INVOICE.reading!, supplier: evil, number: "javascript:alert(1)" };
  const said = { ...INVOICE, supplier: evil, file_name: evil, subject: evil, sender: evil, reading };
  const history = [{ at: INVOICE.arrived, who: evil, what: evil, facts: { file: evil } }];
  const why = failed({ rule: "account", why: evil });
  const row = { ...said, reasons: [evil] };
  const pages = [
    form({ ...said, history }, why),
    form({ ...said, history, state: "loaded" }),
    form({ ...said, reading: null, problem: "broken" }),
    renderToStaticMarkup(<List rows={[row]} openId={null} link={(id) => `/${id}`} open={nothing} />),
  ];
  for (const html of pages) {
    expect(html).not.toMatch(/<script|<img|href="javascript/);
    expect(html).toContain("&lt;script&gt;");
  }
});

test("cada paso del historial se cuenta en palabras", () => {
  const event = (what: string, facts = {}, who = "Ana") => told({ at: "", who, what, facts });
  const fixed = { total: { before: "1", now: "2" }, taxes: { before: ["3"], now: [] } };
  const signed = event("approved", { fixed, confirmed: ["dates"], unseen: ["due", "paper"] });
  expect(signed).toBe(
    "Ana signed. Total: 1 became 2. Tax: 3 became nothing. Checked by hand: the dates. " +
      "Signed although the page could not see: due date, the paper.",
  );
  expect(event("rejected", { reason: "Not ours" })).toBe("Ana rejected it: Not ours");
  for (const what of ["received", "read", "noticed", "loaded", "load_refused", "n8n_did_not_answer"])
    expect(event(what)).not.toContain(what);
});

test("cuando la API dice que no, se entiende por qué", () => {
  expect(explain(new TypeError("Failed to fetch"))).toBe(WORDS.offline);
  expect(explain(new Refused(500, "error"))).toBe(WORDS.offline);
  expect(explain(new Refused(409, "supplier_exists"))).toContain("already a supplier");
  expect(explain(new Refused(422, "cannot_use", { field: "due" }))).toContain("due date");
});

const page = { width: 595, height: 842, pieces: [], notes: [] };
const box: Box = {
  sheet: 0, x: 500, y: 800, w: 60, h: 10, text: "", exact: true, size: 10, turn: 0, crowded: false,
};
const paper = {
  sheets: [page], urls: { 0: "blob:x" }, failed: false, link: "/api/invoices/7/pdf", number: 0,
  turn: nothing, selected: "total" as const, doubted: ["total" as Field], pick: nothing,
  spots: (field: Field) => (field === "total" ? [box] : []),
};

test("el papel marca el dato elegido, rodea lo dudoso y lleva el sello al final", () => {
  const html = renderToStaticMarkup(<Sheet {...paper} />);
  expect(html).toContain('class="hit on"');
  expect(html).toContain('class="pencil"');
  const done = renderToStaticMarkup(<Sheet {...paper} stamp={{ word: "SIGNED", who: "Ana" }} />);
  expect(done).toContain("SIGNED");
});

test("si el PDF no se puede dibujar, queda el link", () => {
  const html = renderToStaticMarkup(<Sheet {...paper} sheets={[]} failed />);
  expect(html).toContain('href="/api/invoices/7/pdf"');
  expect(html).toContain("cannot be shown");
});

test("al acercar, el dato queda adentro y no se sale de la hoja", () => {
  const view = near(box, page);
  expect(view.x + view.w).toBeLessThanOrEqual(page.width);
  expect(view.y + view.h).toBeLessThanOrEqual(page.height);
  expect(view.y).toBeLessThan(box.y);
  expect(ring(box)).not.toContain("NaN");
});
