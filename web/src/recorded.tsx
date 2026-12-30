// La demo: la misma página, pero contesta una grabación de la API (record_demo.py) y no hay servidor.
// Acá no se decide nada: lo que no está grabado se dice, y no se inventa.

import type { AppProps } from "./App";
import { type Api, Refused } from "./api";
import recording from "./demo.json";
import { useWords } from "./lang";
import { type Desk, FIELDS, type Invoice, type Row, type Supplier, type Trial, type Values } from "./types";
import type { Lang } from "./words";

const TRIP = 2500; // lo que tarda en llegar a Dolibarr, en milisegundos
const AS_IT_CAME = "as_it_came";
const CODE = "https://github.com/Lucas-Arce6/invoice-inbox";

/** Una factura mientras espera, y todo lo que se puede hacer con ella. De lo firmado y lo rechazado
 *  se grabó solo lo que cambia. */
interface Scene {
  invoice: Invoice;
  answers: { values: Values; trial: Trial; signed?: Partial<Invoice>; loaded?: Partial<Invoice> }[];
  rejected: Partial<Invoice>;
}

interface Recording {
  desk: Desk;
  suppliers: Record<string, Supplier[]>; // al principio, y después de lo que las cambia
  /** Lo que cambia los controles de otras facturas: a qué dirección se le pide a la API, y con qué. */
  events: Record<string, { path: string; body: Record<string, unknown> }>;
  hints: Record<string, Record<Lang, string>>;
  cases: Record<string, Record<string, Scene>>;
}

const data = recording as unknown as Recording;

const same = (some: Values, other: Values) =>
  FIELDS.every((field) => JSON.stringify(some[field]) === JSON.stringify(other[field]));

const alike = (some: Supplier, other: Supplier) => JSON.stringify(some) === JSON.stringify(other);

export function recorded(trip = TRIP): Api {
  const happened = [AS_IT_CAME];
  const decided = new Map<number, Invoice>();

  /** Anota algo que pasó, si es de lo que cambia a otras facturas. */
  const note = (path: string, body: Record<string, unknown> = {}) => {
    const found = Object.entries(data.events).find(([, event]) => event.path === path);
    if (!found) return false;
    const [name, { body: said }] = found;
    if (Object.entries(body).some(([key, value]) => key !== "by" && value !== said[key])) return false;
    happened.push(name);
    return true;
  };
  const sceneOf = (id: number) => {
    const scenes = data.cases[id];
    if (!scenes) throw new Refused(404, "not_found");
    return scenes[happened.findLast((event) => event in scenes) ?? AS_IT_CAME]!;
  };
  const answerOf = (id: number, values: Values) => {
    const answer = sceneOf(id).answers.find((one) => same(one.values, values));
    if (!answer) throw new Refused(422, "not_recorded");
    return answer;
  };
  /** Cómo queda, con quien lo hizo y la hora de ahora en lo que no estaba antes. */
  const decide = (id: number, news: Partial<Invoice>, by: string, more: Record<string, unknown>) => {
    const { invoice } = sceneOf(id);
    const now = new Date().toISOString();
    const history = (news.history ?? []).map((event, order) => {
      if (order < invoice.history.length) return event;
      if (event.who === "n8n") return { ...event, at: now };
      return { ...event, at: now, who: by, facts: { ...event.facts, ...more } };
    });
    // Con correcciones, la última lectura es de quien firmó.
    return { ...invoice, ...news, history, ...(news.read_by && { read_by: by }) };
  };

  return {
    desk: async () => data.desk,
    rows: async () => {
      const ids = Object.keys(data.cases).map(Number);
      return ids.sort((a, b) => b - a).map((id) => decided.get(id) ?? sceneOf(id).invoice);
    },
    invoice: async (id) => decided.get(id) ?? sceneOf(id).invoice,
    pdf: async (id) => {
      const response = await fetch(link(id));
      if (!response.ok) throw new Refused(response.status, "error");
      return new Uint8Array(await response.arrayBuffer());
    },
    pdfLink: (id) => link(id),
    check: async (id, _version, values) => answerOf(id, values).trial,
    approve: async (id, { by, values, unseen }) => {
      const { signed, loaded } = answerOf(id, values);
      if (!signed || !loaded) throw new Refused(422, "cannot_use");
      // La API anota lo que la página no pudo ver, tal como ella se lo dice.
      const facts = unseen.length ? { unseen } : {};
      const now = decide(id, signed, by, facts);
      const later = decide(id, loaded, by, facts);
      decided.set(id, now);
      setTimeout(() => decided.set(id, later), trip);
      return now;
    },
    reject: async (id, by, _version, reason) => {
      const now = decide(id, sceneOf(id).rejected, by, { reason });
      decided.set(id, now);
      note(`invoices/${id}/reject`);
      return now;
    },
    suppliers: async () => {
      const cards = new Map(data.suppliers[AS_IT_CAME]!.map((card) => [card.id, card]));
      for (const event of happened)
        for (const card of data.suppliers[event] ?? [])
          if (!data.suppliers[AS_IT_CAME]!.some((old) => alike(old, card))) cards.set(card.id, card);
      return [...cards.values()];
    },
    addSupplier: async (card) => {
      if (!note("suppliers", { ...card })) throw new Refused(422, "not_recorded");
    },
    changeAccount: async (supplier, _by, account) => {
      if (!note(`suppliers/${supplier}/account`, { account }))
        throw new Refused(422, "not_recorded");
    },
  };
}

const link = (id: number) =>
  `${import.meta.env.BASE_URL}samples/${data.cases[id]?.[AS_IT_CAME]?.invoice.file_name}`;

/** Lo que la demo dice arriba: de qué se trata, y qué probar con la que está abierta. */
const SAYS = {
  en: {
    title: ["An AI reads the invoice.", "A person signs it."],
    clean: "This one passed every check. Choose who signs, and sign it.",
    marked: "Read what is marked in red, and decide.",
    decided: "This one is decided. Pick another from the pile.",
    recorded: "Recorded demo, with invented invoices.",
    again: "Start again",
    code: "How it works, and the code",
    link: CODE,
  },
  es: {
    title: ["La IA lee la factura.", "La firma una persona."],
    clean: "Esta pasó todos los controles. Elegí quién firma, y firmala.",
    marked: "Leé lo que está marcado en rojo, y decidí.",
    decided: "Esta ya está decidida. Elegí otra de la pila.",
    recorded: "Demo grabada, con facturas inventadas.",
    again: "Empezar de nuevo",
    code: "Cómo funciona, y el código",
    link: `${CODE}#resumen-en-español`,
  },
} satisfies Record<Lang, object>;

function Intro({ row }: { row: Row | undefined }) {
  const { lang } = useWords();
  const say = SAYS[lang];
  const tip = () => {
    if (!row) return "";
    if (row.state !== "waiting") return say.decided;
    const hint = data.hints[row.id]?.[lang];
    if (hint) return hint.charAt(0).toUpperCase() + hint.slice(1);
    return row.reasons.length ? say.marked : say.clean;
  };
  return (
    <>
      <h1>
        {say.title.map((line) => (
          <span key={line}>{line} </span>
        ))}
      </h1>
      <div className="lead">
        <p className="tip">{tip()}</p>
        <p>
          {say.recorded}{" "}
          <button type="button" onClick={() => location.reload()}>
            {say.again}
          </button>
        </p>
      </div>
    </>
  );
}

function Code() {
  const say = SAYS[useWords().lang];
  return <a href={say.link}>{say.code}</a>;
}

export const demo: AppProps = {
  api: recorded(),
  hash: true,
  intro: (row) => <Intro row={row} />,
  links: <Code />,
};
