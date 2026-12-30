// La demo, sin red: todo lo que propone se puede hacer, y lo que no se grabó se dice.

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import recording from "./demo.json";
import { WordsContext } from "./lang";
import { demo, recorded } from "./recorded";
import type { NewSupplier } from "./types";
import { type Lang, WORDS } from "./words";

// En el orden de `MAILS`, en record_demo.py
const FIRST = 1, REPEATED = 14, UNKNOWN = 15, ORDERS = 16, SUM = 18, ACCOUNT = 19;
type Answer = { trial: { checks: { ok: boolean; why: unknown; why_es: unknown }[] } };
const failed = (checks: { ok: boolean }[]) => checks.filter((check) => !check.ok).length;
const no = (reason: string) => expect.objectContaining({ reason });

test("firmar una corrección grabada, y que llegue a Dolibarr", async () => {
  vi.useFakeTimers();
  const api = recorded(1000);
  const values = { due: "27/12/2026" };
  expect(failed((await api.check(ORDERS, 1, values)).checks)).toBe(0);
  const now = await api.approve(ORDERS, { by: "Bruno", version: 1, values, confirmed: [], read: {}, unseen: [] });
  expect([now.state, now.final?.due, now.erp_id]).toEqual(["approved", "2026-12-27", null]);
  expect(now.history.at(-1)).toMatchObject({ who: "Bruno", what: "approved" });
  expect(JSON.stringify(now)).not.toContain("Ana");
  vi.advanceTimersByTime(1000);
  const later = await api.invoice(ORDERS);
  expect([later.state, later.history.at(-1)?.who]).toEqual(["loaded", "n8n"]);
  expect((await api.rows()).find((row) => row.id === ORDERS)?.state).toBe("loaded");
  vi.useRealTimers();
});

test("lo que se firma sin verlo en el papel queda en el historial, como lo anota la API", async () => {
  const api = recorded(0);
  const signature = { by: "Bruno", version: 1, values: {}, confirmed: [], read: {}, unseen: ["due"] };
  const { history } = await api.approve(ORDERS, signature);
  expect(history.at(-1)?.facts).toMatchObject({ fixed: {}, unseen: ["due"] });
  expect(history.slice(0, -1).some((event) => "unseen" in event.facts)).toBe(false);
});

test("lo que no se grabó se dice, y no se inventa", async () => {
  const api = recorded();
  await expect(api.check(SUM, 1, { total: "1,00" })).rejects.toEqual(no("not_recorded"));
  await expect(api.check(SUM, 1, { total: "754.941,58", net: "1" })).rejects.toEqual(no("not_recorded"));
  await expect(api.changeAccount(1, "Ana", "123")).rejects.toEqual(no("not_recorded"));
  await expect(api.invoice(99)).rejects.toEqual(no("not_found"));
  const card = { ...recording.events.supplier_added.body, currency: "USD" } as NewSupplier;
  await expect(api.addSupplier(card)).rejects.toEqual(no("not_recorded"));
});

test("rechazar la primera libera a la repetida, y empezar de nuevo la vuelve a trabar", async () => {
  const api = recorded();
  expect((await api.check(REPEATED, 1, {})).blocked?.reason).toBe("repeated");
  const gone = await api.reject(FIRST, "Ana", 1, "Not ours");
  expect(gone.history.at(-1)).toMatchObject({ who: "Ana", facts: { reason: "Not ours" } });
  expect((await api.check(REPEATED, 1, {})).blocked).toBeNull();
  expect((await recorded().check(REPEATED, 1, {})).blocked?.reason).toBe("repeated");
});

test("el alta de un proveedor y el cambio de cuenta cambian a las que tocan", async () => {
  const api = recorded();
  const { by: _, ...card } = recording.events.supplier_added.body;
  await api.addSupplier({ by: "Bruno", ...card });
  expect(failed((await api.check(UNKNOWN, 1, {})).checks)).toBe(0);
  const { account } = recording.events.account_changed.body;
  await api.changeAccount(2, "Bruno", account);
  expect(failed((await api.check(ACCOUNT, 1, {})).checks)).toBe(0);
  expect(failed((await api.check(6, 1, {})).checks)).toBe(1); // era buena, con la cuenta de antes
  expect(failed((await api.check(UNKNOWN, 1, {})).checks)).toBe(0); // y la otra no se olvidó
  const cards = await api.suppliers();
  expect(cards.find((one) => one.id === 2)?.account).toBe(account);
  expect(cards.map((one) => one.name)).toContain(card.name);
  expect(cards).toHaveLength((await recorded().suppliers()).length + 1);
});

/** Lo que la demo dice arriba con una factura abierta. */
const intro = async (id: number, lang: Lang = "en") => {
  const row = (await demo.api.rows()).find((one) => one.id === id);
  return renderToStaticMarkup(createElement(WordsContext, { value: WORDS[lang] }, demo.intro?.(row)));
};

test("arriba dice que es una demo y qué probar, y lleva al código", async () => {
  const said = await intro(ACCOUNT);
  expect(said).toContain("Recorded demo");
  expect(said).toContain(recording.hints[ACCOUNT].en.slice(1));
  expect(renderToStaticMarkup(demo.links)).toContain('href="https://github.com/Lucas-Arce6/invoice-inbox"');
});

test("también en castellano, con todas sus pistas, y las que no tienen dicen qué hacer", async () => {
  const hints = recording.hints as Record<string, { en: string; es: string }>;
  for (const id of Object.keys(recording.cases)) {
    const said = await intro(Number(id), "es");
    expect(said).toContain("Demo grabada");
    if (hints[id]) expect(said).toContain(hints[id].es.slice(1));
    else expect(said).toMatch(/Elegí quién firma|Leé lo que está marcado/);
    expect(said).not.toMatch(/invoice|sign it/i);
  }
});

test("la grabación trae cada motivo en los dos idiomas", () => {
  for (const scenes of Object.values(recording.cases))
    for (const { invoice, answers } of Object.values(scenes)) {
      expect(invoice.reasons_es).toHaveLength(invoice.reasons.length);
      for (const { ok, why, why_es } of (answers as Answer[]).flatMap(({ trial }) => trial.checks))
        expect([typeof why, typeof why_es]).toEqual(ok ? ["object", "object"] : ["string", "string"]);
    }
});
