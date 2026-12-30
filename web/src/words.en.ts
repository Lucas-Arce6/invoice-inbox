// Lo que dice la página, en inglés. En castellano, lo mismo y en el mismo orden: words.es.ts

import type { Doubt } from "./find";
import type { Check, Field, Invoice, Row } from "./types";

const LABELS: Record<Field, string> = {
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

/** Cómo se nombra un dato en medio de una frase. */
const the = (field: Field) =>
  ({ tax_id: "tax ID", number: "invoice number", issued: "issue date", due: "due date" })[
    field as "due"
  ] ?? LABELS[field].toLowerCase();

const blocked = (reason: string, field?: Field) =>
  ({
    repeated: "This invoice arrived before, so it can only be rejected.",
    unknown_supplier: "Add the supplier before you sign.",
    cannot_use: field
      ? `Correct the ${the(field)}: as it is written, it cannot be loaded.`
      : "One of the values cannot be loaded as it is written.",
  })[reason] ?? "It cannot be signed like this.";

export type Lang = "en" | "es";

export const EN = {
  lang: "en" as Lang,
  locale: "en-GB",
  other: "En español", // el botón dice a qué idioma lleva, en ese idioma
  name: "Invoice inbox",
  titled: (invoice: string) => `${invoice}, invoice inbox`,
  labels: LABELS,
  the,

  /** Quién firmó. Si pasó sola, la API anota "the checks". */
  signer: (who: string) => who,

  // Lo que escribe la API viene en los dos idiomas.
  why: (check: Pick<Check, "why" | "why_es">) => check.why,
  reasons: (row: Pick<Row, "reasons" | "reasons_es">) => row.reasons,

  // La lista
  toReview: (many: number) => `To review ${many}`,
  done: (many: number) => `Done ${many}`,
  noneDone: "Nothing signed or rejected yet.",
  noneToReview: "Nothing to review. An invoice shows up here when its email arrives.",
  allPassed: "All checks passed",
  more: (many: number) => `and ${many} more`,
  states: {
    received: "Being read",
    approved: "On its way to Dolibarr",
    loaded: "In Dolibarr",
    rejected: "Rejected",
  } as Record<string, string>,

  // El papel
  paperName: "The invoice, as it arrived",
  broken: "This PDF cannot be shown here. You can still open it and fill in the form.",
  openPdf: "Open the PDF",
  openingPdf: "Opening the PDF…",
  page: (number: number) => `Page ${number} of the PDF`,
  previousPage: "Previous page",
  nextPage: "Next page",
  pageOf: (number: number, all: number) => `${number} of ${all}`,
  zoomIn: "Zoom in",
  wholePage: "Whole page",
  stamp: { signed: "SIGNED", rejected: "REJECTED" },
  by: (who: string) => `by ${who}`,

  // La ficha
  opening: "Opening the invoice…",
  unread: "Nobody has read it. Type what you see on the paper.",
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
  copyPaper: "Copy what the paper says",
  openFirst: "Open the first one",
  sure: "I checked this and it is fine",
  paperSays: (said: string) => `The paper says ${said}`,
  anotherTax: "Add another tax",
  none: "None",
  nextInvoice: "Next invoice",
  doubt: (doubt: Doubt, typed = false) => {
    if (doubt.why === "undrawn")
      return "The paper cannot be shown here, so nobody has looked for hidden text. Open the PDF and compare each value.";
    const it = the(doubt.field);
    if (doubt.why === "crowded")
      return `Something else is written on the same spot as this ${it}. Compare it with what you see on the paper.`;
    if (doubt.why === "lost") return `This ${it} was not found on the paper. Look for it before you sign.`;
    const { value, printed, also } = doubt;
    if (also) return `${value} is also in hidden text. Compare the ${it} with what you see on the paper.`;
    if (typed) return `${value} is only in hidden text: it cannot be seen on the invoice.`;
    if (!printed) return `The AI read ${value} from hidden text: it cannot be seen on the invoice.`;
    return `The invoice says ${printed.text}, but the AI read ${value} from hidden text.`;
  },
  hiddenText: "Hidden on the paper:",

  // La firma
  signedBy: "Signed by",
  rejectedBy: "Rejected by",
  choose: "Choose",
  sign: "Sign",
  reject: "Reject",
  rejectInvoice: "Reject invoice",
  whyReject: "Why do you reject it?",
  sayWhy: "Say why, so the supplier can be told.",
  back: "Back",
  checkAgain: "Check again",
  tick: "Tick each point above once you have checked it, or correct it.",
  whoSigns: "Choose who signs.",
  looking: "Looking at the paper…",
  unchecked: "The checks have not been done with what is written now.",
  fillIn: "Fill in the form first.",
  mismatch: "Correct the supplier or the tax ID, or reject the invoice.",
  blocked,

  // Lo que la API contestó que no
  refused: (reason: string, field?: Field) =>
    ({
      not_found: "That invoice does not exist.",
      unknown_reviewer: "That person is not on the list of people who sign.",
      needs_a_reason: "Say why you reject it.",
      supplier_exists: "There is already a supplier with that tax ID.",
      unconfirmed: "Something new needs to be checked. Look at the points above.",
      not_recorded: "This demo is recorded, and that change is not in the recording.",
    })[reason] ?? blocked(reason, field),
  offline: "The inbox does not answer. Nothing was saved.",
  changed: "This invoice changed while you were looking at it. Check it again.",
  gone: (row: Pick<Row, "state">, who: string) =>
    `${who || "Somebody"} ${row.state === "rejected" ? "rejected" : "signed"} this invoice while you were looking at it. Your changes were not saved.`,
  empty: "empty",

  // Las fichas de los proveedores
  addSupplier: "Add supplier",
  confirmFirst:
    "Copied from this invoice. Confirm it with the supplier some other way first: a false invoice brings false data.",
  supplierName: "Name",
  addToList: "Add to the list",
  callThem:
    "Call the supplier on a number you already had: a changed account is a common fraud.",
  changeOnFile: "Change the account on file",
  fromNowOn: (name: string, account: string) =>
    `From now on, invoices from ${name} will be compared with ${account}. To accept it only this once, tick the box below instead.`,
  changeAccount: "Change the account",
  signerFirst: "Choose who signs at the end of the form first.",

  // De dónde vino, y qué pasó después
  origin: "Where it came from",
  sentBy: (one: Pick<Invoice, "sender" | "subject" | "file_name">) =>
    `Sent by ${one.sender || "nobody"}, in the email “${one.subject}”. File: ${one.file_name}.`,
  rules: {
    one_invoice: "one invoice",
    complete: "all the data",
    in_the_text: "on the paper",
    adds_up: "the sum",
    dates: "the dates",
    supplier: "the supplier",
    not_seen: "not a repeat",
    account: "the bank account",
    limit: "the amount",
  } as Record<string, string>,
  nothing: "nothing",
  thePaper: "the paper",
  told: {
    received: "The email arrived.",
    unread: "It could not be read.",
    read: (who: string) =>
      `Read by ${{ ai: "the AI", recorded: "the AI", rules: "the handwritten rules" }[who] ?? (who || "nobody")}.`,
    noticed: "The office was told by email.",
    signed: (who: string) => `${who} signed.`,
    fixed: (label: string, before: string, now: string) => `${label}: ${before} became ${now}.`,
    checked: (rules: string) => `Checked by hand: ${rules}.`,
    unseen: (fields: string) => `Signed although the page could not see: ${fields}.`,
    rejected: (who: string, reason: string) => `${who} rejected it: ${reason}`,
    loaded: (draft: string) => `Loaded in Dolibarr as draft ${draft}.`,
    different: (what: string) =>
      `Dolibarr saved something different (${what}). A person has to look at it.`,
    silent: "The program that loads it did not answer. It tries again every day.",
  },
};

export type Words = typeof EN;
