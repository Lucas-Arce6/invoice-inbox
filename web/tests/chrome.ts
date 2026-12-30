/** Un navegador de verdad, sin ventana, para medir la página.
 *
 * Usa el Chrome o el Edge que ya está instalado y le habla por su puerto de control, el mismo que usan sus
 * herramientas de desarrollo. Así no hace falta bajar otro navegador ni sumar una librería. */
import { type ChildProcess, spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const PLACES = [
  process.env.CHROME,
  "/usr/bin/google-chrome", "/usr/local/bin/google-chrome", "/usr/bin/chromium",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ...[process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"]].flatMap((base) =>
    base
      ? [join(base, "Google/Chrome/Application/chrome.exe"), join(base, "Microsoft/Edge/Application/msedge.exe")]
      : [],
  ),
];

/** El que haya en esta compu. Donde no hay, estos tests se saltean; en GitHub, fallan. */
export const CHROME = PLACES.find((path) => path && existsSync(path));

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

export interface Tab {
  goto(url: string): Promise<void>;
  /** Corre una función en la página, con esos datos, y devuelve lo que contesta. */
  run<T, A extends unknown[]>(work: (...given: A) => T | Promise<T>, ...given: A): Promise<T>;
  /** Espera hasta que la función conteste que sí. */
  until<A extends unknown[]>(ask: (...given: A) => unknown, ...given: A): Promise<void>;
  /** Un click donde está ese elemento, con el mouse de verdad: si algo lo tapa, le toca a lo que tapa. */
  click(selector: string): Promise<void>;
  /** Escribe donde está el foco. */
  type(text: string): Promise<void>;
  press(key: keyof typeof KEYS, shift?: boolean): Promise<void>;
  resize(width: number, height: number): Promise<void>;
  errors: string[];
  close(): Promise<void>;
}

const KEYS = { Tab: 9, Enter: 13, Space: 32 };

export async function openChrome() {
  const folder = mkdtempSync(join(tmpdir(), "chrome-"));
  const program = spawn(
    CHROME!,
    [
      "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${folder}`, "--no-first-run",
      "--disable-background-networking", "--disable-component-update",
      // Una máquina de GitHub no tiene mouse enchufado: sin esto, la página se cree en un celular.
      "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4",
      ...(process.platform === "linux" ? ["--no-sandbox"] : []), "about:blank",
    ],
    { stdio: "ignore" },
  );
  /** Cierra el navegador, como sea, y borra lo que dejó. */
  async function close(ask?: () => Promise<unknown>) {
    const over = () => program.exitCode !== null || program.signalCode !== null || program.pid === undefined;
    if (!over()) {
      const gone = new Promise((done) => program.once("exit", done));
      const force = setTimeout(() => program.kill("SIGKILL"), 5_000);
      if (ask) ask().catch(() => program.kill());
      else program.kill("SIGKILL");
      await gone;
      clearTimeout(force);
    }
    rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
  let socket: WebSocket;
  try {
    socket = await connect(program, folder);
  } catch (error) {
    await close();
    throw error;
  }

  type Message = { id?: number; sessionId?: string; method?: string; params?: any; result?: any; error?: { message: string } };
  const waiting = new Map<number, (message: Message) => void>();
  const listeners = new Map<string, (message: Message) => void>();
  let count = 0;
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(String(data)) as Message;
    if (message.id) waiting.get(message.id)?.(message);
    else if (message.sessionId) listeners.get(message.sessionId)?.(message);
  };
  const send = (method: string, params: object = {}, sessionId?: string): Promise<any> =>
    new Promise((done, fail) => {
      const id = ++count;
      waiting.set(id, ({ error, result }) => {
        waiting.delete(id);
        if (error) fail(new Error(`${method}: ${error.message}`));
        else done(result);
      });
      socket.send(JSON.stringify({ id, method, params, sessionId }));
    });

  /** Una pestaña nueva. `calm`: como quien pidió menos movimiento. `touch`: con dedos, sin mouse. */
  async function tab({ width = 1440, height = 900, calm = true, touch = width < 900 } = {}): Promise<Tab> {
    // Cada una en su propio perfil: lo que se recuerda en una no aparece en otra.
    const { browserContextId } = await send("Target.createBrowserContext");
    const { targetId } = await send("Target.createTarget", { url: "about:blank", browserContextId });
    const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
    const ask = (method: string, params?: object) => send(method, params, sessionId);
    const errors: string[] = [];
    let loaded = () => {};
    listeners.set(sessionId, ({ method, params }) => {
      if (method === "Runtime.exceptionThrown")
        errors.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text);
      // Lo que la página quiso hacer y sus propias reglas (CSP) no la dejaron.
      if (method === "Log.entryAdded" && params.entry.source === "security") errors.push(params.entry.text);
      if (method === "Page.loadEventFired") loaded();
    });
    for (const domain of ["Page", "Runtime", "Log"]) await ask(`${domain}.enable`);
    await ask("Emulation.setFocusEmulationEnabled", { enabled: true }); // varias pestañas a la vez
    if (touch) {
      await ask("Emulation.setTouchEmulationEnabled", { enabled: true });
      await ask("Emulation.setEmitTouchEventsForMouse", { enabled: false });
    }
    const features = [{ name: "prefers-reduced-motion", value: calm ? "reduce" : "no-preference" }];
    await ask("Emulation.setEmulatedMedia", { features });
    const resize = async (width: number, height: number) => {
      await ask("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: touch });
    };
    await resize(width, height);

    const run: Tab["run"] = (work, ...given) => evaluate(`(${work})(...${JSON.stringify(given)})`);
    const evaluate = async (expression: string) => {
      const { result, exceptionDetails } = await ask("Runtime.evaluate", {
        expression, awaitPromise: true, returnByValue: true,
      });
      if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
      return result.value;
    };
    const until: Tab["until"] = async (question, ...given) => {
      for (const end = Date.now() + 15_000; Date.now() < end; await wait(40))
        if (await evaluate(`!!(${question})(...${JSON.stringify(given)})`).catch(() => false)) return;
      throw new Error(`Nunca pasó: ${question} ${JSON.stringify(given)}`);
    };
    return {
      errors, run, until, resize,
      async goto(url) {
        const arrived = new Promise<void>((done) => (loaded = done));
        const { errorText } = await ask("Page.navigate", { url });
        if (errorText) throw new Error(`${url}: ${errorText}`);
        await arrived;
      },
      async click(selector) {
        const [x, y] = await run((what: string) => {
          const one = document.querySelector(what)!;
          one.scrollIntoView({ block: "nearest", behavior: "instant" });
          const box = one.getBoundingClientRect();
          return [box.left + box.width / 2, box.top + box.height / 2];
        }, selector);
        for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
          await ask("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
      },
      type: (text) => ask("Input.insertText", { text }),
      async press(key, shift = false) {
        const text = { Enter: "\r", Space: " " }[key as "Enter"];
        const base = { key: key === "Space" ? " " : key, code: key, windowsVirtualKeyCode: KEYS[key], modifiers: shift ? 8 : 0 };
        await ask("Input.dispatchKeyEvent", { type: "keyDown", ...base, ...(text && { text }) });
        await ask("Input.dispatchKeyEvent", { type: "keyUp", ...base });
      },
      async close() {
        listeners.delete(sessionId);
        await send("Target.closeTarget", { targetId });
        await send("Target.disposeBrowserContext", { browserContextId });
      },
    };
  }

  return { tab, close: () => close(() => send("Browser.close")) };
}

/** Espera a que el navegador diga en qué puerto atiende, y lo llama. */
async function connect(program: ChildProcess, folder: string) {
  let failed: Error | undefined;
  program.once("error", (error) => (failed = error));
  const portFile = join(folder, "DevToolsActivePort");
  const ready = () => existsSync(portFile) && readFileSync(portFile, "utf8").includes("\n");
  for (let i = 0; i < 200 && !ready() && !failed && program.exitCode === null; i++) await wait(100);
  if (!ready()) throw failed ?? new Error("El navegador no arrancó.");
  const [port, path] = readFileSync(portFile, "utf8").trim().split("\n");
  const socket = new WebSocket(`ws://127.0.0.1:${port}${path}`);
  await new Promise((done, fail) => ((socket.onopen = done), (socket.onerror = fail)));
  return socket;
}
