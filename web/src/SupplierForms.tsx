// El alta de un proveedor y el cambio de su cuenta. Son decisiones aparte de firmar una factura.
//
// `open` empieza sin valor: `false` es que lo abrió y volvió, y ahí el foco va de nuevo al botón.

import { useId, useState } from "react";
import type { NewSupplier, Reading, Supplier } from "./types";

const COINS = ["ARS", "USD", "EUR"];

export function AddSupplier(props: {
  reading: Reading;
  by: string;
  busy: boolean;
  add: (card: NewSupplier) => void;
}) {
  const { reading, by } = props;
  const [open, setOpen] = useState<boolean>();
  const [name, setName] = useState(reading.supplier ?? "");
  const [taxId, setTaxId] = useState(reading.tax_id ?? "");
  const [account, setAccount] = useState(reading.account ?? "");
  const [currency, setCurrency] = useState("");
  const id = useId();
  if (!open)
    return (
      <button type="button" className="plain" autoFocus={open === false} onClick={() => setOpen(true)}>
        Add supplier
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
      <p>
        Copied from this invoice. Confirm it with the supplier some other way first: a false invoice
        brings false data.
      </p>
      {text("name", "Name", name, setName, 128)}
      {text("tax", "Tax ID", taxId, setTaxId, 40)}
      {text("account", "Bank account", account, setAccount, 60)}
      <div className="row">
        <label htmlFor={`${id}coin`}>Currency</label>
        <select
          id={`${id}coin`}
          value={currency}
          required
          onChange={(event) => setCurrency(event.target.value)}
        >
          <option value="" disabled>
            Choose
          </option>
          {COINS.map((coin) => (
            <option key={coin}>{coin}</option>
          ))}
        </select>
      </div>
      <Send by={by} busy={props.busy} label="Add to the list" back={() => setOpen(false)} />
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
  return (
    <>
      <p>
        Call the supplier on a number you already had: a changed account is a common fraud.
      </p>
      {!open && (
        <button type="button" className="plain" autoFocus={open === false} onClick={() => setOpen(true)}>
          Change the account on file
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
          <p>
            From now on, invoices from {supplier.name} will be compared with {account}. To accept it only
            this once, tick the box below instead.
          </p>
          <Send by={props.by} busy={props.busy} label="Change the account" back={() => setOpen(false)} />
        </form>
      )}
    </>
  );
}

function Send(props: { by: string; busy: boolean; label: string; back: () => void }) {
  return (
    <>
      {!props.by && <p>Choose who signs at the end of the form first.</p>}
      <div className="acts">
        <button className="main" disabled={props.busy || !props.by}>
          {props.label}
        </button>
        <button type="button" onClick={props.back}>
          Back
        </button>
      </div>
    </>
  );
}
