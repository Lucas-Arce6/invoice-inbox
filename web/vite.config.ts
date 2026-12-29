import { readdirSync, readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vitest/config";

const PDFJS = "node_modules/pdfjs-dist/";
const SITE = "https://lucas-arce6.github.io/invoice-inbox/"; // donde la publica GitHub Pages

/** Lo que pdf.js pide aparte: las letras que un PDF puede no traer, y cómo abrir las fotos de los
 *  escáneres. En `npm run dev` salen directo de `node_modules`. */
function pdfFiles(): Plugin {
  const wanted = (name: string) => /^standard_fonts\/|^wasm\/.*(nowasm|LICENSE)/.test(name);
  return {
    name: "pdf-files",
    apply: "build",
    generateBundle() {
      for (const folder of ["standard_fonts/", "wasm/"])
        for (const name of readdirSync(PDFJS + folder).filter((file) => wanted(folder + file)))
          this.emitFile({
            type: "asset",
            fileName: `pdfjs/${folder}${name}`,
            source: readFileSync(PDFJS + folder + name),
          });
    },
  };
}

/** La demo lleva las facturas de muestra: no hay servidor a quien pedírselas. */
function samples(): Plugin {
  const folder = "../samples/";
  return {
    name: "samples",
    apply: "build",
    generateBundle() {
      for (const name of readdirSync(folder).filter((file) => file.endsWith(".pdf")))
        this.emitFile({
          type: "asset",
          fileName: `samples/${name}`,
          source: readFileSync(folder + name),
        });
    },
  };
}

/** Lo que se ve al compartir el link de la demo: el título, la descripción y una foto. */
function shareCard(): Plugin {
  return {
    name: "share-card",
    apply: "build",
    transformIndexHtml: (html) => {
      const title = /<title>(.+)<\/title>/.exec(html)![1]!;
      const description = /<meta name="description" content="([^"]+)"/.exec(html)![1]!;
      const card = {
        "og:type": "website",
        "og:url": SITE,
        "og:title": title,
        "og:description": description,
        "og:image": `${SITE}preview.png`,
        "twitter:card": "summary_large_image",
      };
      return Object.entries(card).map(([name, content]) => ({
        tag: "meta",
        attrs: { [name.startsWith("og:") ? "property" : "name"]: name, content },
        injectTo: "head",
      }));
    },
    generateBundle() {
      const source = readFileSync("../docs/media/preview.png");
      this.emitFile({ type: "asset", fileName: "preview.png", source });
    },
  };
}

/** La barra de arriba: la publica el portfolio (Lucas-Arce6.github.io) en el mismo dominio que la demo.
 *  Si el archivo no está, la demo anda igual, con su propio botón de idioma. */
function portfolioFrame() {
  return {
    name: "portfolio-frame",
    apply: "build",
    transformIndexHtml: () => [
      {
        tag: "script",
        attrs: { src: "/frame.js", "data-project": "invoice-inbox" },
        injectTo: "body-prepend",
      },
    ],
  } satisfies Plugin;
}

// La página de verdad vive en la raíz de la API, que es quien la entrega. La demo tiene que andar en
// cualquier carpeta de cualquier servidor de archivos.
export default defineConfig(({ mode }) => ({
  base: mode === "demo" ? "./" : "/",
  plugins: [pdfFiles(), ...(mode === "demo" ? [samples(), shareCard(), portfolioFrame()] : [])],
  test: {
    css: true, // sin esto Vitest vacía los estilos, y un test los lee
    testTimeout: 30_000, // hay tests que dibujan todas las facturas, y las máquinas de GitHub a veces son lentas
  },
  // `npm run dev` es para tocar la página: le pide los datos a la API, que corre aparte.
  server: { proxy: { "/api": { target: "http://127.0.0.1:8070", changeOrigin: true } } },
}));
