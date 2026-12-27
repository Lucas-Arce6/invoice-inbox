// Abrir un PDF, saber qué dice y dibujarlo. Es lo único que habla con pdf.js.

import type { PDFDocumentProxy } from "pdfjs-dist";
import type { Picture, Piece, Rect, Sheet, Turn } from "./find";

/** Lo que cambia entre el navegador y los tests, que corren sin pantalla. */
export interface Tools {
  getDocument: typeof import("pdfjs-dist").getDocument;
  files: string; // dónde están las letras y los programas que pdf.js pide aparte
  canvas: () => HTMLCanvasElement;
}

/** Las del navegador. pdf.js pesa más que toda la página: se trae recién acá. */
export async function browser(): Promise<Tools> {
  const [{ getDocument, GlobalWorkerOptions }, { default: worker }] = await Promise.all([
    import("pdfjs-dist"),
    import("pdfjs-dist/build/pdf.worker.min.mjs?url"),
  ]);
  GlobalWorkerOptions.workerSrc = worker;
  const files = import.meta.env.DEV ? "/node_modules/pdfjs-dist/" : `${import.meta.env.BASE_URL}pdfjs/`;
  return {
    getDocument,
    files: new URL(files, document.baseURI).href,
    canvas: () => document.createElement("canvas"),
  };
}

const SCALE = 3; // puntos dibujados por punto del papel: se puede acercar y se lee
// El archivo lo manda un desconocido, y puede estar hecho para trabar el navegador.
const MAX_SHEETS = 20; // lo mismo que acepta el lector (PdfConfig, en invoices/pdf.py)
const MAX_LETTERS = 200_000;
const MAX_PIXELS = 6_000_000; // por hoja. Una A4 lleva 4,5 millones
const MAX_SIDE = 8_000;
const AT_HAND = 4; // hojas dibujadas que se guardan: cada una ocupa unos 20 MB

interface Drawing {
  picture: Picture;
  image: Blob;
}

export class Paper {
  private drawn = new Map<number, Promise<Drawing>>();

  private constructor(
    private pdf: PDFDocumentProxy,
    readonly sheets: Sheet[],
    private canvas: Tools["canvas"],
  ) {}

  static async open(data: Uint8Array, { getDocument, files, canvas }: Tools): Promise<Paper> {
    const pdf = await getDocument({
      data,
      standardFontDataUrl: `${files}standard_fonts/`,
      wasmUrl: `${files}wasm/`,
      useWasm: false, // así la página no necesita permiso para correr nada más que lo suyo
      useSystemFonts: false, // que se vea igual en cualquier compu
      enableXfa: false,
      verbosity: 0,
    }).promise;
    if (pdf.numPages > MAX_SHEETS) throw new Error("too many pages");
    const sheets: Sheet[] = [];
    let letters = 0;
    for (let number = 1; number <= pdf.numPages; number++) {
      const page = await pdf.getPage(number);
      const { width, height, transform } = page.getViewport({ scale: 1 });
      const { items } = await page.getTextContent();
      const pieces = items.flatMap((item) =>
        "str" in item && item.str.trim() ? [placed(item, transform)] : [],
      );
      letters += pieces.reduce((sum, piece) => sum + piece.text.length, 0);
      if (letters > MAX_LETTERS) throw new Error("too much text");
      const notes = (await page.getAnnotations())
        .filter((note) => note.subtype !== "Link" && note.subtype !== "Popup")
        .map(({ rect: [x, y, right, top] }) =>
          between([...onSheet(transform, x, y), ...onSheet(transform, right, top)]),
        );
      sheets.push({ width, height, pieces, notes });
    }
    return new Paper(pdf, sheets, canvas);
  }

  /** Los puntos de una hoja dibujada. */
  async draw(sheet: number): Promise<Picture> {
    return (await this.paint(sheet)).picture;
  }

  /** La misma hoja, como una imagen para mostrar. */
  async image(sheet: number): Promise<Blob> {
    return (await this.paint(sheet)).image;
  }

  private paint(sheet: number) {
    const known = this.drawn.get(sheet);
    if (known) return known;
    const drawing = this.render(sheet); // una sola vez por hoja, aunque la pidan dos a la vez
    this.drawn.set(sheet, drawing);
    const [oldest] = this.drawn.keys();
    if (this.drawn.size > AT_HAND) this.drawn.delete(oldest!);
    return drawing;
  }

  private async render(sheet: number): Promise<Drawing> {
    const page = await this.pdf.getPage(sheet + 1);
    const { width: w, height: h } = page.getViewport({ scale: 1 });
    const scale = Math.min(SCALE, Math.sqrt(MAX_PIXELS / (w * h)), MAX_SIDE / Math.max(w, h));
    const viewport = page.getViewport({ scale });
    const canvas = this.canvas();
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    const canvasContext = canvas.getContext("2d", { willReadFrequently: true });
    if (!canvasContext) throw new Error("no canvas");
    await page.render({ canvas, canvasContext, viewport }).promise;
    const { data, width, height } = canvasContext.getImageData(0, 0, canvas.width, canvas.height);
    const image = await new Promise<Blob>((done, fail) =>
      canvas.toBlob((blob) => (blob ? done(blob) : fail(new Error("no image")))),
    );
    return { picture: { data, width, height, scale }, image };
  }

  close() {
    void this.pdf.loadingTask.destroy();
  }
}

/** Un punto del PDF en la hoja que se muestra. Ahí se mide desde abajo, y la hoja puede venir girada. */
const onSheet = ([a = 0, b = 0, c = 0, d = 0, e = 0, f = 0]: number[], x: number, y: number) =>
  [a * x + c * y + e, b * x + d * y + f] as const;

/** El lugar de un pedazo de texto. */
function placed(
  item: { str: string; transform: number[]; width: number; height: number },
  page: number[],
): Piece {
  const [ta = 0, tb = 0, tc = 0, td = 0, te = 0, tf = 0] = item.transform;
  const run = Math.hypot(ta, tb) || 1;
  const rise = Math.hypot(tc, td) || 1;
  const along = [(ta / run) * item.width, (tb / run) * item.width] as const;
  const up = [(tc / rise) * item.height * 0.8, (td / rise) * item.height * 0.8] as const;
  const down = [(tc / rise) * item.height * -0.2, (td / rise) * item.height * -0.2] as const;
  const corners = [down, up].flatMap(([ux, uy]) =>
    [[0, 0] as const, along].map(([x, y]) => onSheet(page, te + x + ux, tf + y + uy)),
  );
  // Hacia dónde se lee en la hoja que se muestra: a la derecha es 0, y para abajo, un cuarto de vuelta.
  const [from, to] = [onSheet(page, 0, 0), onSheet(page, ta, tb)];
  const angle = Math.atan2(to[1] - from[1], to[0] - from[0]);
  const turn = ((Math.round(angle / (Math.PI / 2)) + 4) % 4) as Turn;
  return { text: item.str, size: item.height, turn, ...between(corners.flat()) };
}

/** El rectángulo que encierra a unos puntos, dados como x, y, x, y... */
function between(points: number[]): Rect {
  const xs = points.filter((_, order) => order % 2 === 0);
  const ys = points.filter((_, order) => order % 2 === 1);
  const [x, y] = [Math.min(...xs), Math.min(...ys)];
  return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
}
