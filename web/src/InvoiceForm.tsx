// La ficha: lo que se leyó, lo que hay que mirar, y la firma. Dibuja lo que le dan y no sabe de la API.

import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import type { Box } from "./find";
import { useWords } from "./lang";
import { type Draft, type Form, type Issue, isDone, missing, ticked } from "./state";
import { type Field, FIELDS, inputOf, type Invoice, type Trial } from "./types";
import { type Words, moment, sentence, told, unbroken } from "./words";

export interface FormProps {
  invoice: Invoice;
  draft: Draft;
  trial: Trial;
  issues: Issue[];
  empty: boolean; // nadie la leyó y todavía no se escribió nada
  looked: boolean; // ya se miró si cada dato se ve en el papel
  busy: boolean; // se están haciendo los controles, o se está firmando
  checked: boolean; // los controles son de lo que está escrito ahora
  message: ReactNode; // lo último que contestó la API que no
  reviewers: string[];
  by: string;
  selected: Field;
  onPaper: (field: Field) => Box[];
  choose: (by: string) => void;
  select: (field: Field) => void;
  write: (form: Form) => void;
  settle: () => void; // terminó de escribir: hay que controlar de nuevo
  tick: (issue: Issue, yes: boolean) => void;
  retry: (() => void) | null; // si la API no contestó, pedir los controles de nuevo
  copyPaper: (() => void) | null; // si el papel dice otra cosa, copiarla de ahí
  sign: () => void;
  reject: (reason: string) => void;
  next: (() => void) | null;
  extra: (issue: Issue) => ReactNode; // el alta de un proveedor, o su cuenta nueva
  openCase: (id: number) => void;
}

const LONGEST: Partial<Record<Field, number>> = { supplier: 128, account: 60 };

export function InvoiceForm(props: FormProps) {
  const { invoice, trial, issues } = props;
  const words = useWords();
  const good = trial.checks.filter((check) => check.ok).length;
  const waiting = invoice.state === "waiting";
  const who = signerOf(invoice, words);
  const unread = invoice.problem !== null && !invoice.reading;
  const note = props.message && <div className="note">{props.message}</div>;
  return (
    <section className="form" aria-labelledby="who">
      <h2 id="who" tabIndex={-1}>
        {invoice.reading?.supplier ?? invoice.file_name}
      </h2>
      <p className="sub" role="status">
        {!waiting && words.outcome(invoice, who, invoice.erp_id)}
        {waiting && unread && words.unread}
        {waiting &&
          !unread &&
          (good === trial.checks.length && issues.length
            ? words.passedBut(good)
            : words.passed(good, trial.checks.length))}
      </p>
      <div role="status">{!waiting && note}</div>
      {waiting && unread && <div className="why">{sentence(words.reasons(invoice)[0] ?? "")}</div>}
      {waiting && issues.map((issue) => <Point key={issue.key} issue={issue} {...props} />)}
      {isDone(invoice.state) ? <Signed invoice={invoice} /> : <Fields {...props} />}
      {/* Al lado de los botones, que es donde se está mirando. */}
      <div role="status">{waiting && note}</div>
      {waiting && <End key={invoice.id} {...props} />}
      {!waiting && props.next && (
        <div className="acts">
          <button type="button" className="main" onClick={props.next}>
            {words.nextInvoice}
          </button>
        </div>
      )}
      <Story invoice={invoice} />
    </section>
  );
}

/** Quién decidió: el último que firmó o rechazó. */
export const signerOf = (invoice: Invoice, words: Words) =>
  words.signer(
    invoice.history.findLast(({ what }) => what === "approved" || what === "rejected")?.who ?? "",
  );

/** Un motivo para mirar. Cada uno se confirma por separado, si confirmarlo alcanza para firmar. */
function Point({ issue, ...props }: { issue: Issue } & FormProps) {
  const { trial, draft, copyPaper } = props;
  const words = useWords();
  const first = Number(trial.blocked?.reason === "repeated" && trial.blocked.case);
  const text = useId();
  return (
    <div className="why">
      <p id={text}>{unbroken(issue.text)}</p>
      {issue.key === "in_the_text" && copyPaper && (
        <button type="button" className="plain" onClick={copyPaper}>
          {words.copyPaper}
        </button>
      )}
      {issue.locked && first > 0 && (
        <button type="button" className="plain" onClick={() => props.openCase(first)}>
          {words.openFirst}
        </button>
      )}
      {props.extra(issue)}
      {!trial.blocked && (
        <label className="sure">
          <input
            type="checkbox"
            checked={ticked(issue, draft.sure)}
            aria-describedby={text}
            onChange={(event) => props.tick(issue, event.target.checked)}
          />
          <span>{words.sure}</span>
        </label>
      )}
    </div>
  );
}

function Fields(props: FormProps) {
  const { draft, issues, selected, write, settle, select, onPaper } = props;
  const words = useWords();
  const { form } = draft;
  const locked = props.invoice.state !== "waiting";
  const doubted = issues.flatMap((issue) => issue.fields);
  const last = useRef<HTMLInputElement>(null);
  const [added, setAdded] = useState(0);
  useEffect(() => {
    if (added) last.current?.focus();
  }, [added]);

  const row = (field: Field, value: string, put: (value: string) => Form, order = 0, many = 1) => {
    const id = inputOf(field, order);
    const said = onPaper(field).find((box) => !box.exact)?.text;
    const look = [
      "row",
      field === selected && "sel",
      doubted.includes(field) && "bad",
    ];
    return (
      <div className={look.filter(Boolean).join(" ")} key={id}>
        <label htmlFor={id}>
          {words.labels[field]}
          {many > 1 && ` ${order + 1}`}
        </label>
        <input
          id={id}
          ref={field === "taxes" && order === many - 1 ? last : undefined}
          value={value}
          maxLength={LONGEST[field] ?? 40}
          autoComplete="off"
          spellCheck={false}
          disabled={locked}
          onFocus={() => select(field)}
          onChange={(event) => write(put(event.target.value))}
          onBlur={settle}
          onKeyDown={(event) => event.key === "Enter" && settle()}
          aria-describedby={said && field !== "taxes" ? `${id}-paper` : undefined}
        />
        {said && field !== "taxes" && (
          <small id={`${id}-paper`}>{words.paperSays(said)}</small>
        )}
      </div>
    );
  };
  return (
    <div className="fields">
      {FIELDS.map((field) => {
        if (field !== "taxes")
          return row(field, form[field], (value) => ({ ...form, [field]: value }));
        const put = (order: number) => (value: string) => ({
          ...form,
          taxes: form.taxes.map((tax, at) => (at === order ? value : tax)),
        });
        return (
          <div key="taxes">
            {form.taxes.map((tax, at) => row("taxes", tax, put(at), at, form.taxes.length))}
            {!locked && selected === "taxes" && form.taxes.length < 10 && (
              <button
                type="button"
                className="more"
                onClick={() => {
                  write({ ...form, taxes: [...form.taxes, ""] });
                  setAdded(added + 1);
                }}
              >
                {words.anotherTax}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}

function End(props: FormProps) {
  const { trial, issues, draft, by, busy } = props;
  const words = useWords();
  const [asking, setAsking] = useState(false);
  const [back, setBack] = useState(false); // volvió de rechazar: el foco, donde estaba
  const [reason, setReason] = useState("");
  const [empty, setEmpty] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  const signs = useId();
  const { empty: nothing, checked, looked } = props;
  const left =
    (nothing && words.fillIn) ||
    (!checked && !busy && words.unchecked) ||
    missing(issues, trial.blocked, draft.sure, by, words) ||
    (!looked && words.looking) ||
    null;
  useEffect(() => {
    if (asking) box.current?.focus();
  }, [asking]);

  const people = (
    <div className="by">
      <label htmlFor={signs}>{asking ? words.rejectedBy : words.signedBy}</label>
      <select id={signs} value={by} onChange={(event) => props.choose(event.target.value)}>
        <option value="" disabled>
          {words.choose}
        </option>
        {props.reviewers.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
    </div>
  );
  if (asking)
    return (
      <form
        className="end reject"
        onSubmit={(event) => {
          event.preventDefault();
          setEmpty(!reason.trim());
          if (reason.trim() && by) props.reject(reason.trim());
          else if (!reason.trim()) box.current?.focus();
        }}
      >
        <div>
          <label htmlFor="reason">{words.whyReject}</label>
          <input
            id="reason"
            ref={box}
            maxLength={500}
            autoComplete="off"
            value={reason}
            aria-invalid={empty}
            aria-describedby={empty ? "say-why" : undefined}
            onChange={(event) => setReason(event.target.value)}
          />
          {empty && <small className="bad" id="say-why">{words.sayWhy}</small>}
        </div>
        {people}
        <div className="acts">
          <button className="main" disabled={busy || !by}>
            {words.rejectInvoice}
          </button>
          <button
            type="button"
            onClick={() => {
              setAsking(false);
              setBack(true);
            }}
          >
            {words.back}
          </button>
        </div>
      </form>
    );
  return (
    <div className="end sign">
      {people}
      <div className="acts">
        {props.retry && (
          <button type="button" onClick={props.retry}>
            {words.checkAgain}
          </button>
        )}
        <button
          type="button"
          className="main"
          disabled={busy || !checked || left !== null}
          aria-describedby="left"
          onClick={props.sign}
        >
          {words.sign}
        </button>
        <button type="button" autoFocus={back} disabled={busy} onClick={() => setAsking(true)}>
          {words.reject}
        </button>
      </div>
      <p className="left" id="left" role="status">
        {left}
      </p>
    </div>
  );
}

/** Lo que se firmó, ya entendido como números y fechas. En una rechazada, lo que se había leído. */
function Signed({ invoice }: { invoice: Invoice }) {
  const { final, reading } = invoice;
  const words = useWords();
  const said: Partial<Record<Field, string | string[] | null>> = final
    ? { ...reading, ...final, supplier: reading?.supplier, tax_id: reading?.tax_id }
    : { ...reading };
  return (
    <dl className="fields">
      {FIELDS.map((field) => {
        const value = said[field];
        const text = Array.isArray(value) ? value.join(" + ") : value;
        return (
          <div className="row" key={field}>
            <dt>{words.labels[field]}</dt>
            <dd>{text || words.none}</dd>
          </div>
        );
      })}
    </dl>
  );
}

function Story({ invoice }: { invoice: Invoice }) {
  const words = useWords();
  return (
    <details className="story">
      <summary>{words.origin}</summary>
      <p>{words.sentBy(invoice)}</p>
      <ol>
        {invoice.history.map((event, order) => (
          <li key={order}>
            <time dateTime={event.at}>{moment(event.at, words)}</time> {told(event, words)}
          </li>
        ))}
      </ol>
    </details>
  );
}
