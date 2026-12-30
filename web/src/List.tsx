// La fila de facturas: las que esperan a una persona, o las terminadas.

import { useEffect, useRef } from "react";
import { useWords } from "./lang";
import type { Row } from "./types";

export function List(props: {
  rows: Row[];
  openId: number | null;
  link: (id: number) => string;
  open: (id: number) => void;
}) {
  const list = useRef<HTMLUListElement>(null);
  // Que la abierta se vea en la fila. Se mueve solo la fila: la página se queda donde está.
  const known = props.rows.some((row) => row.id === props.openId);
  useEffect(() => {
    const all = list.current;
    const one = all?.querySelector("[aria-current]")?.getBoundingClientRect();
    if (!all || !one) return;
    const box = all.getBoundingClientRect();
    if (one.left < box.left || one.right > box.right) all.scrollLeft += one.left - box.left;
    if (one.top < box.top || one.bottom > box.bottom) all.scrollTop += one.top - box.top;
  }, [props.openId, known]);
  return (
    <ul className="list" ref={list}>
      {props.rows.map((row) => (
        <li key={row.id}>
          <a
            href={props.link(row.id)}
            aria-current={row.id === props.openId || undefined}
            onClick={(event) => {
              if (event.ctrlKey || event.metaKey || event.shiftKey) return; // en otra pestaña
              event.preventDefault();
              props.open(row.id);
            }}
          >
            <b>{row.supplier ?? row.file_name}</b>
            {row.number && <span className="number">{row.number}</span>}
            <Status row={row} />
          </a>
        </li>
      ))}
    </ul>
  );
}

function Status({ row }: { row: Row }) {
  const words = useWords();
  if (row.state !== "waiting") return <span>{words.states[row.state]}</span>;
  const [first, ...more] = words.reasons(row);
  if (!first) return <span>{words.allPassed}</span>;
  const text = first.charAt(0).toUpperCase() + first.slice(1);
  return (
    <span className="bad">
      <svg viewBox="0 0 20 14" aria-hidden="true">
        <path d="M5 2.6C-.5 4-.3 11.6 7 12.6S20 10.500 18.600 5.600 9 .5 3.600 4.200" />
      </svg>
      <span className="why-line">{text}</span>
      {more.length > 0 && <span className="others">{words.more(more.length)}</span>}
    </span>
  );
}
