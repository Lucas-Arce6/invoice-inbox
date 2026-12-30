// Una factura abierta: junta el papel, la ficha y los pedidos a la API.

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { type Api, Refused } from "./api";
import { type Box, plain } from "./find";
import { InvoiceForm, signerOf } from "./InvoiceForm";
import { useWords } from "./lang";
import { Sheet } from "./Sheet";
import {
  type Draft,
  type Form,
  type Issue,
  changes,
  draftOf,
  isDone,
  issues as issuesOf,
  readingOf,
  taken,
} from "./state";
import { AddSupplier, ChangeAccount } from "./SupplierForms";
import { Tie } from "./Tie";
import { type Field, FIELDS, inputOf, type Invoice, type Supplier, type Trial, type Values } from "./types";
import { spots, usePaper } from "./usePaper";
import { type Words, explain, isOffline } from "./words";

const SOON = 3000; // cada cuánto se mira si ya llegó a Dolibarr, en milisegundos
const PATIENCE = 20; // y cuántas veces

/** Lo último que hay que decir. Se escribe al mostrarlo, por si en el medio se cambia de idioma. */
interface Said {
  in: (words: Words) => ReactNode;
  offline?: boolean;
}

const saying = (error: unknown): Said => ({
  in: (words) => explain(error, words),
  offline: isOffline(error),
});

export interface PageProps {
  api: Api;
  id: number;
  reviewers: string[];
  by: string;
  choose: (by: string) => void;
  drafts: Map<number, Draft>; // lo escrito en cada una, por si se mira otra en el medio
  changed: () => void; // la lista quedó vieja
  next: (() => void) | null;
  openCase: (id: number) => void;
}

const compact = (raw: string | null) => plain(raw ?? "").replace(/[^A-Z0-9]/g, "");
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function InvoicePage(props: PageProps) {
  const { api, id, by, drafts, changed } = props;
  const [invoice, setInvoice] = useState<Invoice>();
  const [lost, setLost] = useState<{ error: unknown }>();
  const words = useWords();

  useEffect(() => {
    let here = true;
    api.invoice(id).then(
      (found) => here && setInvoice(found),
      (error) => here && setLost({ error }),
    );
    return () => {
      here = false;
    };
  }, [api, id]);

  // La están leyendo, o va camino a Dolibarr: se mira cada tanto hasta que termine.
  const tries = useRef(0);
  const state = invoice?.state;
  useEffect(() => {
    if (state !== "approved" && state !== "received") return;
    const timer = setInterval(() => {
      if (++tries.current > PATIENCE) return clearInterval(timer);
      api.invoice(id).then(
        (now) => {
          setInvoice(now);
          if (now.state !== state) changed();
        },
        () => {},
      );
    }, SOON);
    return () => clearInterval(timer);
  }, [api, id, state, changed]);

  if (lost)
    return (
      <section className="folder">
        <h2 className="form">{explain(lost.error, words)}</h2>
      </section>
    );
  if (!invoice)
    return (
      <section className="folder">
        <p className="form">{words.opening}</p>
      </section>
    );
  return (
    <Open
      {...props}
      key={invoice.state === "received" ? "received" : "read"}
      by={by}
      invoice={invoice}
      setInvoice={setInvoice}
      drafts={drafts}
    />
  );
}

function Open(props: PageProps & { invoice: Invoice; setInvoice: (invoice: Invoice) => void }) {
  const { api, id, by, drafts, changed, invoice, setInvoice } = props;
  const words = useWords();
  const waiting = invoice.state === "waiting";
  const [draft, setDraft] = useState(() => drafts.get(id) ?? draftOf(invoice.reading));
  const [trial, setTrial] = useState<Trial>({ checks: invoice.checks, blocked: null });
  const [tried, setTried] = useState<Values>(); // con qué correcciones se hicieron los controles
  const [busy, setBusy] = useState(waiting); // al abrirla se piden los controles
  const [message, setMessage] = useState<Said | null>(null);
  const [picked, setPicked] = useState<Field>();
  const [turned, setTurned] = useState<number>();

  const values = changes(invoice.reading, draft.form);
  const reading = readingOf(draft.form);
  const [wanted, setWanted] = useState(0);
  const paper = usePaper(api, invoice, reading, wanted);
  const unread = invoice.problem !== null && !invoice.reading;
  const untouched = Object.keys(values).length === 0;
  const empty = unread && untouched;
  const issues = empty ? [] : issuesOf(trial, waiting ? paper.doubts : [], words, values);
  const selected = picked ?? issues[0]?.fields.at(-1) ?? "total";
  const onPaper = (field: Field) => spots(paper.places, field, draft.form);
  const seen = useRef(0); // si el dato no está en el papel (se está escribiendo), no se cambia de hoja
  const number = turned ?? onPaper(selected)[0]?.sheet ?? seen.current;
  seen.current = number;
  useEffect(() => setWanted(number), [number]);

  const keep = (next: Draft) => {
    drafts.set(id, next);
    setDraft(next);
  };

  /** Pide los controles con lo que hay escrito, y dice si salió bien. Si mientras tanto se pidió otra
   *  cosa, no vale. */
  const turn = useRef(0);
  const check = useCallback(
    async (now: Values, version: number): Promise<boolean> => {
      const mine = ++turn.current;
      setBusy(true);
      try {
        const result = await api.check(id, version, now);
        if (mine !== turn.current) return false;
        setTrial(result);
        setTried(now);
        setMessage(null);
        return true;
      } catch (error) {
        if (mine !== turn.current) return false;
        if (isStale(error)) await refresh(now);
        else setMessage(saying(error));
        return false;
      } finally {
        if (mine === turn.current) setBusy(false);
      }
    },
    // eslint-disable-next-line -- `refresh` no cambia lo que hace
    [api, id],
  );
  useEffect(() => {
    if (waiting) void check(changes(invoice.reading, draft.form), invoice.version);
    // eslint-disable-next-line -- al abrirla y cuando cambia de versión, no con cada letra
  }, [waiting, invoice.version, check]);

  /** Alguien la tocó mientras tanto: se muestra cómo quedó, y lo que se había escrito no se pierde. */
  const refresh = async (typed: Values) => {
    try {
      const now = await api.invoice(id);
      setInvoice(now);
      changed();
      setMessage({
        in: (words) =>
          isDone(now.state) ? (
            <Lost typed={typed}>{words.gone(now, signerOf(now, words))}</Lost>
          ) : (
            words.changed
          ),
      });
    } catch (error) {
      setMessage(saying(error));
    }
  };

  /** Firmar, rechazar o tocar la ficha de un proveedor. */
  const act = async (work: () => Promise<Invoice | void>) => {
    setBusy(true);
    setMessage(null);
    try {
      const now = await work();
      if (now) {
        drafts.delete(id);
        setInvoice(now);
        document.getElementById("who")?.focus({ preventScroll: true });
      } else await check(values, invoice.version);
      changed();
    } catch (error) {
      if (isStale(error)) await refresh(values);
      else {
        // Dijo que no porque algo cambió desde los últimos controles: se piden de nuevo, para verlo.
        const old = error instanceof Refused && !(await check(values, invoice.version));
        if (!old) setMessage(saying(error));
      }
    } finally {
      setBusy(false);
    }
  };

  const write = (form: Form) => keep({ ...draft, form });
  const settle = () => {
    if (same(values, tried)) return;
    keep({ ...draft, sure: {} }); // lo que había mirado era con otros datos
    void check(values, invoice.version);
  };

  // Lo que la IA copió mal: el papel lo dice con otros puntos y comas.
  const written = asThePaperSays(draft.form, onPaper, paper.places?.taxes ?? []);
  const copyPaper = same(written, draft.form)
    ? null
    : () => {
        keep({ form: written, sure: {} });
        void check(changes(invoice.reading, written), invoice.version);
      };

  const suppliers = useSuppliers(api, issues.find((issue) => issue.key === "account")?.why);
  const known = suppliers.find((one) => compact(one.tax_id) === compact(reading.tax_id));
  const extra = (issue: Issue) => {
    if (issue.key === "supplier" && issue.locked && issue.facts.why === "unknown")
      return (
        <AddSupplier reading={reading} by={by} busy={busy} add={(card) => act(() => api.addSupplier(card))} />
      );
    const account = reading.account;
    if (issue.key === "account" && known && account && compact(account) !== compact(known.account))
      return (
        <ChangeAccount
          supplier={known}
          account={account}
          by={by}
          busy={busy}
          change={() => act(() => api.changeAccount(known.id, by, account))}
        />
      );
    return null;
  };

  const doubted = waiting ? issues.flatMap((issue) => issue.fields) : [];
  const folder = useRef<HTMLDivElement>(null);
  const select = (field: Field) => {
    setPicked(field);
    setTurned(undefined);
  };
  const pick = (field: Field, at: number) => {
    select(field);
    // En un celular, elegir en el papel no tiene que abrir el teclado encima.
    if (matchMedia("(hover: hover)").matches) document.getElementById(inputOf(field, at))?.focus({ preventScroll: true });
  };
  return (
    <div className="folder" ref={folder}>
      <Sheet
        {...paper}
        link={api.pdfLink(id)}
        number={number}
        turn={setTurned}
        spots={onPaper}
        selected={selected}
        doubted={doubted}
        pick={pick}
        stamp={
          isDone(invoice.state)
            ? {
                kind: invoice.state === "rejected" ? "rejected" : "signed",
                who: signerOf(invoice, words),
              }
            : undefined
        }
      />
      <InvoiceForm
        invoice={invoice}
        draft={draft}
        trial={trial}
        issues={issues}
        empty={empty}
        looked={paper.looked}
        busy={busy}
        checked={same(values, tried)}
        message={message?.in(words)}
        reviewers={props.reviewers}
        by={by}
        selected={selected}
        onPaper={onPaper}
        choose={props.choose}
        select={select}
        write={write}
        settle={settle}
        tick={({ key, why }, yes) => {
          const { [key]: _, ...rest } = draft.sure;
          keep({ ...draft, sure: yes ? { ...rest, [key]: why } : rest });
        }}
        retry={
          message?.offline && !same(values, tried)
            ? () => void check(values, invoice.version)
            : null
        }
        copyPaper={copyPaper}
        sign={() =>
          act(() =>
            api.approve(id, {
              by,
              version: invoice.version,
              values,
              ...taken(issues, draft.sure),
            }),
          )
        }
        reject={(reason) => act(() => api.reject(id, by, invoice.version, reason))}
        next={props.next}
        extra={extra}
        openCase={props.openCase}
      />
      <Tie folder={folder} name={selected} bad={doubted.includes(selected)} />
    </div>
  );
}

const isStale = (error: unknown) =>
  error instanceof Refused && ["changed", "not_waiting"].includes(error.reason);

function Lost({ typed, children }: { typed: Values; children: ReactNode }) {
  const words = useWords();
  const fields = FIELDS.filter((field) => field in typed);
  return (
    <>
      <p>{children}</p>
      {fields.length > 0 && (
        <ul>
          {fields.map((field) => (
            <li key={field}>
              {words.labels[field]}: {[typed[field]].flat().join(" + ") || words.empty}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

type Boxes = Pick<Box, "exact" | "text">[];

/** El formulario con cada dato escrito como está en el papel. */
export function asThePaperSays(form: Form, onPaper: (field: Field) => Boxes, taxes: Boxes[]): Form {
  const said = (boxes: Boxes, value: string) => {
    const [box] = boxes;
    return box && !box.exact ? box.text : value;
  };
  const places = [...taxes]; // las casillas vacías no tienen lugar en el papel
  const written = Object.entries(form).map(([field, value]) => [
    field,
    Array.isArray(value)
      ? value.map((tax) => (tax.trim() ? said(places.shift() ?? [], tax) : tax))
      : said(onPaper(field as Field), value),
  ]);
  return Object.fromEntries(written) as Form;
}

/** Las fichas, si hay algo que mirar en la cuenta. Con otro motivo se piden de nuevo: cambió alguna. */
function useSuppliers(api: Api, why: string | undefined): Supplier[] {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  useEffect(() => {
    if (why !== undefined) api.suppliers().then(setSuppliers, () => {});
  }, [api, why]);
  return suppliers;
}
