import { readdirSync, readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vitest/config";

const PDFJS = "node_modules/pdfjs-dist/";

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

// La página de verdad vive en la raíz de la API, que es quien la entrega. La demo tiene que andar en
// cualquier carpeta de cualquier servidor de archivos.
export default defineConfig(({ mode }) => ({
  base: mode === "demo" ? "./" : "/",
  plugins: [pdfFiles(), ...(mode === "demo" ? [samples()] : [])],
  test: { css: true }, // sin esto Vitest vacía los estilos, y un test los lee
  // `npm run dev` es para tocar la página: le pide los datos a la API, que corre aparte.
  server: { proxy: { "/api": { target: "http://127.0.0.1:8070", changeOrigin: true } } },
}));
