import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import type { Api } from "./api";
import { InvoicePage } from "./InvoicePage";
import { WordsContext, useLang } from "./lang";
import { List } from "./List";
import { type Draft, idIn, isDone, nextOf } from "./state";
import type { Desk, Row } from "./types";
import { WORDS, explain } from "./words";

const AGAIN = 15_000; // cada cuánto se mira si llegó otra factura, en milisegundos
const SIGNER = "invoice-inbox signer";

export interface AppProps {
  api: Api;
  hash?: boolean; // la demo no tiene servidor que atienda /invoices/12: va después del "#"
  banner?: (id: number | null) => ReactNode;
}

export function App({ api, hash = false, banner }: AppProps) {
  const [desk, setDesk] = useState<Desk>();
  const [rows, setRows] = useState<Row[]>();
  const [problem, setProblem] = useState<{ error: unknown }>();
  const [done, setDone] = useState(false);
  const [by, setBy] = useState(() => remembered());
  const drafts = useRef(new Map<number, Draft>());
  const { id, go, link } = useAddress(hash);
  const [lang, setLang] = useLang();
  const words = WORDS[lang];
  const other = lang === "es" ? "en" : "es";

  const refresh = useCallback(() => {
    api.rows().then(
      (now) => {
        setRows(now);
        setProblem(undefined);
      },
      (error) => setProblem({ error }),
    );
  }, [api]);
  useEffect(() => {
    api.desk().then(setDesk, () => {}); // si no contesta, ya lo dice la lista
    refresh();
    const timer = setInterval(() => document.hidden || refresh(), AGAIN);
    return () => clearInterval(timer);
  }, [api, refresh]);

  // Sin una elegida, se abre la primera que espera. Queda en la dirección: si no, al firmarla se iría.
  const first = rows?.find((row) => row.state === "waiting")?.id;
  useEffect(() => {
    if (id === null && first !== undefined) go(first, true);
  }, [id, first, go]);
  useEffect(() => {
    const row = rows?.find((one) => one.id === id);
    document.title = row ? words.titled(row.supplier ?? row.file_name) : words.name;
  }, [rows, id, words]);

  const choose = (name: string) => {
    setBy(name);
    try {
      localStorage.setItem(SIGNER, name);
    } catch {
      // sin memoria en el navegador, se elige cada vez
    }
  };
  const all = rows ?? [];
  const toReview = all.filter((row) => !isDone(row.state));
  const shown = done ? all.filter((row) => isDone(row.state)) : toReview;
  const next = id === null ? null : nextOf(all, id);
  return (
    <WordsContext value={words}>
      {banner?.(id)}
      <header className="top">
        <h1>{words.name}</h1>
        <button type="button" className="lang" lang={other} onClick={() => setLang(other)}>
          {words.other}
        </button>
        <div className="tabs">
          <button type="button" aria-pressed={!done} onClick={() => setDone(false)}>
            {words.toReview(toReview.length)}
          </button>
          <button type="button" aria-pressed={done} onClick={() => setDone(true)}>
            {words.done(all.length - toReview.length)}
          </button>
        </div>
      </header>
      <main className="body">
        <div className="side">
          {problem && <p className="note">{explain(problem.error, words)}</p>}
          {rows && !shown.length && (
            <p>{done ? words.noneDone : words.noneToReview}</p>
          )}
          <List rows={shown} openId={id} link={link} open={go} />
        </div>
        {id !== null && (
          <InvoicePage
            key={id}
            api={api}
            id={id}
            reviewers={desk?.reviewers ?? []}
            by={desk?.reviewers.includes(by) ? by : ""}
            choose={choose}
            drafts={drafts.current}
            changed={refresh}
            next={next === null ? null : () => go(next)}
            openCase={go}
          />
        )}
      </main>
    </WordsContext>
  );
}

function remembered(): string {
  try {
    return localStorage.getItem(SIGNER) ?? "";
  } catch {
    return "";
  }
}

/** Qué factura está abierta, según la dirección. Así el botón de volver anda, y un link se comparte. */
function useAddress(hash: boolean) {
  const read = useCallback(() => idIn(hash ? location.hash : location.pathname), [hash]);
  const link = useCallback((id: number) => `${hash ? "#" : ""}/invoices/${id}`, [hash]);
  const [id, setId] = useState(read);
  useEffect(() => {
    const look = () => setId(read());
    addEventListener("popstate", look);
    addEventListener("hashchange", look);
    return () => {
      removeEventListener("popstate", look);
      removeEventListener("hashchange", look);
    };
  }, [read]);
  const go = useCallback(
    (next: number, instead = false) => {
      history[instead ? "replaceState" : "pushState"](null, "", link(next));
      setId(next);
      if (!instead) scrollTo(0, 0);
    },
    [link],
  );
  return { id, go, link };
}
