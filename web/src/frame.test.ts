// La demo publicada lleva la barra del portfolio. (tsc no lo mira: vite.config.ts usa Node, y acá no están sus tipos.)

import { expect, test } from "vitest";
import config from "../vite.config";
import styles from "./styles.css?raw";

const tags = (mode: string) => {
  const { plugins } = config({ mode, command: "build" });
  const found = plugins.find((one) => one.name === "portfolio-frame");
  return found?.transformIndexHtml();
};

test("la demo carga la barra del portfolio, antes que nada", () => {
  expect(tags("demo")).toEqual([
    { tag: "script", attrs: { src: "/frame.js", "data-project": "invoice-inbox" }, injectTo: "body-prepend" },
  ]);
});

test("la página de verdad, que vive con la API, no la lleva", () => {
  expect(tags("production")).toBeUndefined();
});

test("con la barra arriba, lo que ella ya tiene no se repite", () => {
  expect(styles).toContain("[data-framed] :is(.lang, .demo a) { display: none; }");
});
