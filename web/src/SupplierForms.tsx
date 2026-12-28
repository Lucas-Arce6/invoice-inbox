// El alta de un proveedor y el cambio de su cuenta. Son decisiones aparte de firmar una factura.
//
// `open` empieza sin valor: `false` es que lo abrió y volvió, y ahí el foco va de nuevo al botón.

import { useId, useState } from "react";
import { useWords } from "./lang";
import type { NewSupplier, Reading, Supplier } from "./types";

const COINS = ["ARS", "USD", "EUR"];

export function AddSupplier(props: {
  reading: Reading;
  by: string;
  busy: boolean;
  add: (card: NewSupplier) => void;
}) {
  const { reading, by } = props;
  const words = useWords();
  const [open, setOpen] = useState<boolean>();
  const [name, setName] = useState(reading.supplier ?? "");
  const [taxId, setTaxId] = useState(reading.tax_id ?? "");
  const [account, setAccount] = useState(reading.account ?? "");
  const [currency, setCurrency] = useState("");
  const id = useId();
  if (!open)
    return (
      <button type="button" className="plain" autoFocus={open === false} onClick={() => setOpen(true)}>
        {words.addSupplier}
      </button>
    );
  const text = (key: string, label: string, value: string, put: (value: string) => void, most: number) => (
    <div className="row">
      <label htmlFor={id + key}>{label}</label>
      <input
        id={id + key}
        value={value}
        maxLength={most}
        required={key !== "account"}
        autoFocus={key === "name"}
        autoComplete="off"
        onChange={(event) => put(event.target.value)}
      />
    </div>
  );
  return (
    <form
      className="card"
      onSubmit={(event) => {
        event.preventDefault();
        props.add({ by, name, tax_id: taxId, currency, account: account.trim() || null });
      }}
    >
      <p>{words.confirmFirst}</p>
      {text("name", words.supplierName, name, setName, 128)}
      {text("tax", words.labels.tax_id, taxId, setTaxId, 40)}
      {text("account", words.labels.account, account, setAccount, 60)}
      <div className="row">
        <label htmlFor={`${id}coin`}>{words.labels.currency}</label>
        <select
          id={`${id}coin`}
          value={currency}
          required
          onChange={(event) => setCurrency(event.target.value)}
        >
          <option value="" disabled>
            {words.choose}
          </option>
          {COINS.map((coin) => (
            <option key={coin}>{coin}</option>
          ))}
        </select>
      </div>
      <Send by={by} busy={props.busy} label={words.addToList} back={() => setOpen(false)} />
    </form>
  );
}

export function ChangeAccount(props: {
  supplier: Supplier;
  account: string;
  by: string;
  busy: boolean;
  change: () => void;
}) {
  const [open, setOpen] = useState<boolean>();
  const { supplier, account } = props;
  const words = useWords();
  return (
    <>
      <p>{words.callThem}</p>
      {!open && (
        <button type="button" className="plain" autoFocus={open === false} onClick={() => setOpen(true)}>
          {words.changeOnFile}
        </button>
      )}
      {open && (
        <form
          className="card"
          onSubmit={(event) => {
            event.preventDefault();
            props.change();
          }}
        >
          <p>{words.fromNowOn(supplier.name, account)}</p>
          <Send by={props.by} busy={props.busy} label={words.changeAccount} back={() => setOpen(false)} />
        </form>
      )}
    </>
  );
}

function Send(props: { by: string; busy: boolean; label: string; back: () => void }) {
  const words = useWords();
  return (
    <>
      {!props.by && <p>{words.signerFirst}</p>}
      <div className="acts">
        <button className="main" disabled={props.busy || !props.by}>
          {props.label}
        </button>
        <button type="button" onClick={props.back}>
          {words.back}
        </button>
      </div>
    </>
  );
}
