import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { type FormProps, InvoiceForm } from "./InvoiceForm";
import { AddSupplier, ChangeAccount } from "./SupplierForms";
import { WordsContext, firstLang, pickLang } from "./lang";
import { Refused } from "./api";
import { List } from "./List";
import { Sheet, ring } from "./Sheet";
import { INVOICE, checks } from "./sample";
import { draftOf, issues, taken } from "./state";
import type { Doubt, Placed, Trick } from "./find";
import { type Check, FIELDS, type Field, type Invoice, type State, type Trial } from "./types";
import { type Lang, WORDS, type Words, explain, told, unbroken } from "./words";

const EN = WORDS.en;

const nothing = () => {};

const drawn = (what: ReactNode, lang: Lang = "en") =>
  renderToStaticMarkup(<WordsContext value={WORDS[lang]}>{what}</WordsContext>);

function form(
  one: Partial<Invoice> = {},
  trial: Partial<Trial> = {},
  more: Partial<FormProps> = {},
  lang: Lang = "en",
) {
  const invoice = { ...INVOICE, ...one };
  const full = { checks: invoice.checks, blocked: null, ...trial };
  return drawn(
    <InvoiceForm
      invoice={invoice}
      draft={draftOf(invoice.reading)}
      trial={full}
      issues={issues(full, [], WORDS[lang])}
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
    lang,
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
  expect(html).toContain(EN.looking);
});

test("con algo escrito sin controlar no se puede firmar, pero sí rechazar", () => {
  const html = form({}, {}, { checked: false, message: "Not in the recording." });
  expect(signable(html)).toBe(false);
  expect(html).toContain(EN.unchecked);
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
  const html = form({}, {}, { checked: false, message: EN.offline, retry: nothing });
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
    expect(html).toContain(EN.fillIn);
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
  const event = (what: string, facts = {}, who = "Ana") => told({ at: "", who, what, facts }, EN);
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
  expect(explain(new TypeError("Failed to fetch"), EN)).toBe(EN.offline);
  expect(explain(new Refused(500, "error"), EN)).toBe(EN.offline);
  expect(explain(new Refused(409, "supplier_exists"), EN)).toContain("already a supplier");
  expect(explain(new Refused(422, "cannot_use", { field: "due" }), EN)).toContain("due date");
});

const page = { width: 595, height: 842, pieces: [], notes: [] };
const box: Placed = {
  at: 0, sheet: 0, x: 500, y: 800, w: 60, h: 10, text: "", exact: true, size: 10, turn: 0, crowded: false,
};
const paper = {
  sheets: [page], urls: { 0: "blob:x" }, failed: false, link: "/api/invoices/7/pdf", number: 0,
  turn: nothing, selected: "total" as const, doubted: ["total" as Field], doubts: [], pick: nothing,
  spots: (field: Field) => (field === "total" ? [box] : []),
};

test("el papel marca el dato elegido, rodea lo dudoso y lleva el sello al final", () => {
  const html = renderToStaticMarkup(<Sheet {...paper} />);
  expect(html).toContain('class="hit on"');
  expect(html).toContain('class="pencil"');
  const done = renderToStaticMarkup(<Sheet {...paper} stamp={{ kind: "signed", who: "Ana" }} />);
  expect(done).toContain("SIGNED");
});

const TRICK: Trick = {
  why: "blank", field: "total", value: "1,00", also: false,
  hidden: { ...box, text: "pay 1,00" }, printed: { ...box, y: 100, text: "9,00" },
};

test("si el dato salió de un texto escondido, el papel muestra ese texto y lo que dice la factura", () => {
  const show = (more = {}) => renderToStaticMarkup(<Sheet {...paper} doubts={[TRICK]} {...more} />);
  expect(show()).toContain("<q>pay 1,00</q>");
  expect(show()).toContain('class="printed"');
  for (const other of [{ selected: "due" }, { doubted: [] }, { urls: {} }, { sheets: [page, page], number: 1, urls: { 1: "blob:y" } }])
    expect(show(other), JSON.stringify(other)).not.toMatch(/pay 1,00|printed/);
});

test("una fecha con guiones no se parte en dos renglones", () => {
  expect(unbroken("read 2026-12-14 from it, half-way")).toBe("read 2026-\u206012-\u206014 from it, half-way");
});

test("el cartel del texto escondido no tapa lo que dice la factura", () => {
  const placed = (hiddenY: number, printedY: number) => {
    const trick = { ...TRICK, hidden: { ...box, y: hiddenY }, printed: { ...box, y: printedY } };
    const html = renderToStaticMarkup(<Sheet {...paper} doubts={[trick]} />);
    const [, side, far] = /class="hidden" style="(top|bottom):([\d.]+)%/.exec(html)!;
    return [side, Math.round((Number(far) * page.height) / 100)];
  };
  expect(placed(800, 100)).toEqual(["bottom", 842 - 800 + 14]);
  expect(placed(800, 740)).toEqual(["bottom", 842 - 740 + 14]);
  expect(placed(60, 100)).toEqual(["top", 100 + 10 + 14]);
  expect(placed(60, 30)).toEqual(["top", 60 + 10 + 14]);
});

test("el aviso de un texto escondido nombra lo que dice la factura y lo que leyó la IA", () => {
  const { printed: _, ...alone } = TRICK;
  expect(EN.doubt(TRICK)).toBe("The invoice says 9,00, but the AI read 1,00 from hidden text.");
  expect(WORDS.es.doubt(TRICK)).toBe("La factura dice 9,00, pero la IA leyó 1,00 de un texto escondido.");
  for (const words of [EN, WORDS.es])
    for (const some of [alone, { ...TRICK, also: true }]) {
      expect(words.doubt(some)).toContain("1,00");
      expect(words.doubt(some)).not.toContain("9,00");
    }
});

test("mientras la hoja no está dibujada no hay marcas sobre un papel vacío", () => {
  const html = renderToStaticMarkup(<Sheet {...paper} urls={{}} />);
  expect(html).toContain(EN.openingPdf);
  expect(html).not.toContain("hit");
  expect(html).not.toContain("pencil");
});

test("si el PDF no se puede dibujar, queda el link", () => {
  const html = renderToStaticMarkup(<Sheet {...paper} sheets={[]} failed />);
  expect(html).toContain('href="/api/invoices/7/pdf"');
  expect(html).toContain("cannot be shown");
});

test("el círculo a lápiz da la vuelta por afuera de la palabra, sea corta o larga", () => {
  for (const w of [12, 60, 300]) {
    const one = { ...box, x: 100, w };
    const [x, y, ...rest] = ring(one).match(/-?[\d.]+/g)!.map(Number);
    // La primera curva va por la izquierda: a mitad de camino está afuera de la palabra.
    const [ax, ay, bx, by, cx, cy] = rest;
    const half = (a: number, b: number, c: number, d: number) => (a + 3 * b + 3 * c + d) / 8;
    expect(half(x!, ax!, bx!, cx!)).toBeLessThan(one.x);
    expect(half(y!, ay!, by!, cy!)).toBeGreaterThan(one.y);
  }
});

/** Una duda de cada clase. */
const DOUBTS: Doubt[] = [
  TRICK, { ...TRICK, also: true }, { ...TRICK, printed: undefined },
  { why: "crowded", field: "due" }, { why: "lost", field: "due" }, { why: "undrawn" },
];

/** Los textos que se ven, y los que lee un lector de pantalla. */
const texts = (html: string) =>
  new Set(
    [...html.matchAll(/>([^<>]*\p{L}{2}[^<>]*)</gu), ...html.matchAll(/alt="([^"]+)"/g)].map((one) =>
      one[1]!.trim(),
    ),
  );

test("en castellano no queda nada en inglés, y al revés", () => {
  const all = checks(...INVOICE.checks.map(({ rule }) => ({ rule })));
  const first = { reason: "repeated", case: "3" };
  const facts = { fixed: { due: { before: "1", now: "" } }, confirmed: ["dates"], unseen: ["due", "paper"] };
  const whats = ["received", "read", "noticed", "approved", "rejected", "loaded", "load_refused"];
  const history = [...whats, "n8n_did_not_answer"].map((what) => ({ at: INVOICE.arrived, who: "ai", what, facts }));
  const reading = { ...INVOICE.reading!, supplier: null, taxes: ["1", "2"] };
  const supplier = { id: 1, name: "ACME", tax_id: "1", currency: "ARS", account: "2", direct_debit: false };
  const rows = (["received", "waiting", "approved", "loaded", "rejected"] as State[]).map((state, id) => ({
    ...INVOICE, id, state,
  }));
  const stopped = { ...INVOICE, id: 9, reasons: ["one", "two"], reasons_es: ["uno", "dos"] };
  const box = { ...paper.spots("total")[0]!, exact: false, text: "9" };
  const everything = (lang: Lang) => {
    const words = WORDS[lang];
    return [
      form({ history }, { checks: all }, { onPaper: () => [box], copyPaper: nothing, selected: "taxes" }, lang),
      form({}, { checks: all, blocked: first }, {}, lang),
      form({ reading }, {}, { looked: false, retry: nothing, by: "" }, lang),
      form({ reading: null, problem: "locked", reasons: ["en"], reasons_es: ["es"] }, {}, { empty: true }, lang),
      form({}, {}, { issues: issues({ checks: [], blocked: null }, DOUBTS, words) }, lang),
      drawn(<Sheet {...paper} doubts={[{ ...TRICK, hidden: { ...TRICK.hidden, text: "9" } }]} />, lang),
      ...rows.map(({ state }) => form({ state, history, erp_id: 12 }, {}, { next: nothing }, lang)),
      drawn(<List rows={[...rows, stopped]} openId={9} link={String} open={nothing} />, lang),
      drawn(<Sheet {...paper} sheets={[page, page]} />, lang),
      drawn(<Sheet {...paper} stamp={{ kind: "signed", who: "Ana" }} />, lang),
      drawn(<Sheet {...paper} stamp={{ kind: "rejected", who: "Ana" }} />, lang),
      drawn(<Sheet {...paper} sheets={[]} />, lang),
      drawn(<Sheet {...paper} sheets={[]} failed />, lang),
      drawn(<AddSupplier reading={reading} by="" busy={false} add={nothing} />, lang),
      drawn(<ChangeAccount supplier={supplier} account="3" by="" busy={false} change={nothing} />, lang),
    ].join("");
  };
  const english = texts(everything("en"));
  const both = [...texts(everything("es"))].filter((text) => english.has(text));
  const data = ["Papelera del Sur", "Ana", "Bruno", "ARS", "USD", "EUR", "invoice.pdf", "Total"];
  expect(both.filter((text) => !data.includes(text))).toEqual([]);
  expect(english.size).toBeGreaterThan(70);
});

const refusals = ["repeated", "unknown_supplier", "cannot_use", "not_found", "unknown_reviewer", "needs_a_reason",
  "supplier_exists", "unconfirmed", "not_recorded", "otra cosa"];
const mail = { sender: "", subject: "A", file_name: "a.pdf" };
/** Los textos que se arman con datos, ya armados: uno por cada cosa distinta que pueden decir. */
const BUILT: Record<string, (words: Words) => string[]> = {
  titled: (w) => [w.titled("ACME")],
  the: (w) => FIELDS.map(w.the),
  signer: (w) => [w.signer("the checks")],
  why: (w) => [w.why({ why: "en", why_es: "es" })!],
  reasons: (w) => w.reasons({ reasons: ["en"], reasons_es: ["es"] }),
  toReview: (w) => [w.toReview(1)],
  done: (w) => [w.done(1)],
  more: (w) => [w.more(1)],
  page: (w) => [w.page(1)],
  pageOf: (w) => [w.pageOf(1, 2)],
  by: (w) => [w.by("Ana")],
  passed: (w) => [w.passed(1, 9), w.passed(9, 9)],
  passedBut: (w) => [w.passedBut(9)],
  outcome: (w) => (["approved", "loaded", "rejected"] as const).map((state) => w.outcome({ state }, "Ana", 1)),
  paperSays: (w) => [w.paperSays("1")],
  doubt: (w) => [...DOUBTS.map((doubt) => w.doubt(doubt)), w.doubt(TRICK, true)],
  blocked: (w) => refusals.flatMap((reason) => [w.blocked(reason), w.blocked(reason, "due")]),
  refused: (w) => refusals.flatMap((reason) => [w.refused(reason), w.refused(reason, "due")]),
  gone: (w) => (["approved", "rejected"] as const).flatMap((state) => [w.gone({ state }, ""), w.gone({ state }, "Ana")]),
  fromNowOn: (w) => [w.fromNowOn("ACME", "1")],
  sentBy: (w) => [w.sentBy(mail)],
  "told.read": (w) => ["ai", "recorded", "rules", ""].map(w.told.read),
  "told.signed": (w) => [w.told.signed("Ana")],
  "told.fixed": (w) => [w.told.fixed("-", "1", "2")],
  "told.checked": (w) => [w.told.checked("-")],
  "told.unseen": (w) => [w.told.unseen("-")],
  "told.rejected": (w) => [w.told.rejected("Ana", "-")],
  "told.loaded": (w) => [w.told.loaded("1")],
  "told.different": (w) => [w.told.different("-")],
};

/** Todo lo que dice un idioma, fijo o armado, con su nombre. */
function said(words: Words, group: object = words, path = ""): [string, string][] {
  return Object.entries(group).flatMap(([key, value]): [string, string][] => {
    const name = path + key;
    if (typeof value === "string") return [[name, value]];
    if (typeof value === "object") return said(words, value, `${name}.`);
    return BUILT[name]!(words).map((text, i) => [`${name} ${i}`, text]);
  });
}

test("cada texto está traducido, y entero", () => {
  const english = new Map(said(EN));
  const spanish = said(WORDS.es).filter(([key]) => key !== "other");
  expect(spanish.length).toBeGreaterThan(150);
  expect(spanish.filter(([key, text]) => english.get(key) === text)).toEqual([["labels.total", "Total"]]);
  const mixed = /\b(the|this|that|is|are|was|not|by|of|and|with|it|to|in|on|nobody|somebody)\b/i;
  expect(spanish.filter(([, text]) => mixed.test(text))).toEqual([]);
});

test("en castellano tampoco se escapan los nombres que usa la API", () => {
  const event = (what: string, who: string, facts = {}) => told({ at: "", who, what, facts }, WORDS.es);
  expect(event("load_refused", "n8n", { differs_in: ["due", "total"] })).toContain("(el vencimiento + el total)");
  expect(event("approved", "the checks")).toBe("Firmó el control automático.");
  const history = [{ at: "", who: "the checks", what: "approved", facts: {} }];
  expect(form({ state: "approved", history }, {}, {}, "es")).toContain("La firmó el control automático.");
  expect(form({ state: "approved", history })).toContain("Signed by the checks.");
});

test("el idioma que pidió la dirección se recuerda: al abrir una factura, la dirección cambia", () => {
  const kept = new Map<string, string>();
  const visit = (search: string) => {
    vi.stubGlobal("location", { search });
    vi.stubGlobal("navigator", { language: "en-US" });
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => kept.get(key) ?? null,
      setItem: (key: string, value: string) => kept.set(key, value),
    });
    return firstLang();
  };
  try {
    expect(visit("")).toBe("en");
    expect(kept.size).toBe(0); // lo que eligió el navegador no se anota: puede cambiar
    expect(visit("?lang=es")).toBe("es");
    expect(visit("")).toBe("es");
    vi.stubGlobal("localStorage", undefined);
    expect(firstLang()).toBe("en");
  } finally {
    vi.unstubAllGlobals();
  }
});

test("lo que se tildó en un idioma vale en el otro, y se manda siempre igual", () => {
  const trial = { ...failed({ rule: "dates" }), blocked: null };
  const [english] = issues(trial, [], EN);
  const spanish = issues(trial, [], WORDS.es);
  const sure = { [english!.key]: english!.why };
  expect(spanish[0]!.text).toBe("Dates falló.");
  expect(taken(spanish, sure)).toEqual(taken([english!], sure));
  expect(taken(spanish, sure).read).toEqual({ dates: "dates failed" });
});

test("el idioma lo dice la dirección, si no el que se eligió, y si no el navegador", () => {
  expect(pickLang("?lang=es", "en", "en-US")).toBe("es");
  expect(pickLang("?lang=en", "es", "es-AR")).toBe("en");
  expect(pickLang("", "es", "en-US")).toBe("es");
  expect(pickLang("", null, "es-419")).toBe("es");
  expect(pickLang("", null, "pt-BR")).toBe("en");
});
