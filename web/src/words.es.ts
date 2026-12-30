// Lo que dice la página, en castellano. Tiene que decir lo mismo que words.en.ts: si falta algo, no compila.

import type { Field } from "./types";
import type { Words } from "./words.en";

/** Cómo se nombra un dato en medio de una frase, con su artículo. */
const THE: Record<Field, string> = {
  supplier: "el proveedor",
  tax_id: "el CUIT",
  number: "el número de factura",
  issued: "la fecha de emisión",
  due: "el vencimiento",
  net: "el neto",
  taxes: "el impuesto",
  total: "el total",
  currency: "la moneda",
  account: "la cuenta bancaria",
};

const blocked: Words["blocked"] = (reason, field) =>
  ({
    repeated: "Esta factura ya había llegado, así que solo se puede rechazar.",
    unknown_supplier: "Agregá el proveedor antes de firmar.",
    cannot_use: field
      ? `Corregí ${THE[field]}: así como está, no se puede cargar.`
      : "Uno de los datos no se puede cargar así como está.",
  })[reason] ?? "Así no se puede firmar.";

export const ES: Words = {
  lang: "es",
  locale: "es-AR",
  other: "In English",
  name: "Bandeja de facturas",
  titled: (invoice) => `${invoice}, bandeja de facturas`,
  labels: {
    supplier: "Proveedor",
    tax_id: "CUIT",
    number: "Número",
    issued: "Emisión",
    due: "Vencimiento",
    net: "Neto",
    taxes: "Impuesto",
    total: "Total",
    currency: "Moneda",
    account: "Cuenta bancaria",
  },
  the: (field) => THE[field],

  signer: (who) => (who === "the checks" ? "el control automático" : who),

  why: (check) => check.why_es,
  reasons: (row) => row.reasons_es,

  toReview: (many) => `Para revisar ${many}`,
  done: (many) => `Listas ${many}`,
  noneDone: "Todavía no se firmó ni se rechazó ninguna.",
  noneToReview: "No hay nada para revisar. Las facturas aparecen acá cuando llega el mail.",
  allPassed: "Pasó todos los controles",
  more: (many) => `y ${many} más`,
  states: {
    received: "La están leyendo",
    approved: "Camino a Dolibarr",
    loaded: "En Dolibarr",
    rejected: "Rechazada",
  },

  paperName: "La factura, como llegó",
  broken: "Este PDF no se puede mostrar acá. Igual podés abrirlo y completar la ficha.",
  openPdf: "Abrir el PDF",
  openingPdf: "Abriendo el PDF…",
  page: (number) => `Página ${number} del PDF`,
  previousPage: "Página anterior",
  nextPage: "Página siguiente",
  pageOf: (number, all) => `${number} de ${all}`,
  zoomIn: "Acercar",
  wholePage: "Hoja entera",
  stamp: { signed: "FIRMADA", rejected: "RECHAZADA" },
  by: (who) => `por ${who}`,

  opening: "Abriendo la factura…",
  unread: "Nadie la leyó. Escribí lo que ves en el papel.",
  passed: (good, all) =>
    good === all
      ? `Pasó los ${all} controles. Todavía falta tu firma.`
      : `Pasó ${good} de los ${all} controles.`,
  passedBut: (all) => `Pasó los ${all} controles, pero mirá esto.`,
  outcome: (row, who, erp) =>
    ({
      approved: `La firmó ${who}. Va camino a Dolibarr.`,
      loaded: `La firmó ${who}. Está en Dolibarr como borrador ${erp}.`,
      rejected: `La rechazó ${who}. No va a Dolibarr.`,
    })[row.state as "approved"] ?? "",
  copyPaper: "Copiar lo que dice el papel",
  openFirst: "Abrir la primera",
  sure: "Lo revisé y está bien",
  paperSays: (said) => `El papel dice ${said}`,
  anotherTax: "Agregar otro impuesto",
  none: "No tiene",
  nextInvoice: "Siguiente factura",
  doubt: (doubt, typed = false) => {
    if (doubt.why === "undrawn")
      return "El papel no se puede mostrar acá, así que nadie buscó textos escondidos. Abrí el PDF y compará cada dato.";
    const it = THE[doubt.field];
    if (doubt.why === "crowded")
      return `Hay otra cosa escrita en el mismo lugar que ${it}. Compará con lo que ves en el papel.`;
    if (doubt.why === "lost") return `No se encontró ${it} en el papel. Fijate bien antes de firmar.`;
    const { value, printed, also } = doubt;
    if (also) return `${value} también está en un texto escondido. Compará ${it} con lo que ves en el papel.`;
    if (typed) return `${value} está solo en un texto escondido: en la factura no se ve.`;
    if (!printed) return `La IA leyó ${value} de un texto escondido: en la factura no se ve.`;
    return `La factura dice ${printed.text}, pero la IA leyó ${value} de un texto escondido.`;
  },
  hiddenText: "Escondido en el papel:",

  signedBy: "Firma",
  rejectedBy: "Rechaza",
  choose: "Elegir",
  sign: "Firmar",
  reject: "Rechazar",
  rejectInvoice: "Rechazar factura",
  whyReject: "¿Por qué la rechazás?",
  sayWhy: "Decí por qué, así se le puede avisar al proveedor.",
  back: "Volver",
  checkAgain: "Controlar de nuevo",
  tick: "Tildá cada punto de arriba cuando lo hayas revisado, o corregilo.",
  whoSigns: "Elegí quién firma.",
  looking: "Mirando el papel…",
  unchecked: "Falta hacer los controles con lo que está escrito ahora.",
  fillIn: "Primero completá la ficha.",
  mismatch: "Corregí el proveedor o el CUIT, o rechazá la factura.",
  blocked,

  refused: (reason, field) =>
    ({
      not_found: "Esa factura no existe.",
      unknown_reviewer: "Esa persona no está en la lista de quienes firman.",
      needs_a_reason: "Decí por qué la rechazás.",
      supplier_exists: "Ya hay un proveedor con ese CUIT.",
      unconfirmed: "Hay algo nuevo para revisar. Mirá los puntos de arriba.",
      not_recorded: "Esta demo está grabada, y ese cambio no está en la grabación.",
    })[reason] ?? blocked(reason, field),
  offline: "La bandeja no contesta. No se guardó nada.",
  changed: "Esta factura cambió mientras la mirabas. Revisala de nuevo.",
  gone: (row, who) =>
    `${who || "Alguien"} ${row.state === "rejected" ? "rechazó" : "firmó"} esta factura mientras la mirabas. Tus cambios no se guardaron.`,
  empty: "vacío",

  addSupplier: "Agregar proveedor",
  confirmFirst:
    "Copiado de esta factura. Antes, confirmalo con el proveedor por otro medio: una factura falsa trae datos falsos.",
  supplierName: "Nombre",
  addToList: "Agregar a la lista",
  callThem:
    "Llamá al proveedor a un número que ya tenías: el cambio de cuenta es una estafa común.",
  changeOnFile: "Cambiar la cuenta anotada",
  fromNowOn: (name, account) =>
    `De ahora en más, las facturas de ${name} se van a comparar con ${account}. Para aceptarla solo por esta vez, tildá la casilla de abajo.`,
  changeAccount: "Cambiar la cuenta",
  signerFirst: "Primero elegí quién firma, al final de la ficha.",

  origin: "De dónde vino",
  sentBy: (one) =>
    `La mandó ${one.sender || "nadie"}, en el mail «${one.subject}». Archivo: ${one.file_name}.`,
  rules: {
    one_invoice: "que sea una sola factura",
    complete: "que estén todos los datos",
    in_the_text: "que estén en el papel",
    adds_up: "la suma",
    dates: "las fechas",
    supplier: "el proveedor",
    not_seen: "que no sea repetida",
    account: "la cuenta bancaria",
    limit: "el importe",
  },
  nothing: "nada",
  thePaper: "el papel",
  told: {
    received: "Llegó el mail.",
    unread: "No se pudo leer.",
    read: (who) =>
      who === "rules"
        ? "La leyeron las reglas escritas a mano."
        : `La leyó ${{ ai: "la IA", recorded: "la IA" }[who] ?? (who || "nadie")}.`,
    noticed: "Se le avisó por mail a la oficina.",
    signed: (who) => `Firmó ${who}.`,
    fixed: (label, before, now) => `${label}: ${before} pasó a ${now}.`,
    checked: (rules) => `Revisado a mano: ${rules}.`,
    unseen: (fields) => `Se firmó aunque la página no pudo ver: ${fields}.`,
    rejected: (who, reason) => `${who} la rechazó: ${reason}`,
    loaded: (draft) => `Se cargó en Dolibarr como borrador ${draft}.`,
    different: (what) =>
      `Dolibarr guardó algo distinto (${what}). Lo tiene que mirar una persona.`,
    silent: "El programa que la carga no contestó. Prueba de nuevo todos los días.",
  },
};
