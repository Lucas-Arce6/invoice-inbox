// Un PDF chico escrito a mano, para probar los trucos de quien quiere esconder algo.

export interface Page {
  content: string; // las órdenes de dibujo del PDF
  size?: [number, number];
  rotate?: number;
  notes?: string[]; // anotaciones: se dibujan encima y no son parte del texto
}

/** Un renglón. `x` e `y` se miden desde abajo a la izquierda, como en todo PDF. */
export const write = (text: string, x: number, y: number, how = "", size = 10) =>
  `q ${how} BT /F1 ${size} Tf ${x} ${y} Td (${text}) Tj ET Q\n`;
export const WHITE = "1 1 1 rg";
export const INVISIBLE = "3 Tr";

export function pdf(...pages: Page[]): Uint8Array {
  const objects = ["", "", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"];
  const add = (object: string) => `${objects.push(object)} 0 R`;
  const stream = (content: string, more = "") =>
    add(`<<${more}/Length ${content.length}>>stream\n${content}\nendstream`);
  const kids = pages.map(({ content, size = [595, 842], rotate = 0, notes = [] }) => {
    const body = stream(content);
    const drawn = notes.map((note) => {
      const look = stream(note, "/Type/XObject/Subtype/Form/BBox[0 0 200 20]/Resources<</Font<</F1 3 0 R>>>>");
      return add(`<</Type/Annot/Subtype/Stamp/F 4/Rect[100 695 300 715]/AP<</N ${look}>>>>`);
    });
    return add(
      `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${size.join(" ")}]/Rotate ${rotate}/Contents ${body}` +
        `/Annots[${drawn.join(" ")}]/Resources<</Font<</F1 3 0 R>>>>>>`,
    );
  });
  objects[0] = "<</Type/Catalog/Pages 2 0 R>>";
  objects[1] = `<</Type/Pages/Kids[${kids.join(" ")}]/Count ${kids.length}>>`;
  let file = "%PDF-1.7\n";
  const starts = objects.map((object, order) => {
    const start = file.length;
    file += `${order + 1} 0 obj\n${object}\nendobj\n`;
    return `${String(start).padStart(10, "0")} 00000 n \n`;
  });
  const table = file.length;
  file += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${starts.join("")}`;
  file += `trailer<</Size ${objects.length + 1}/Root 1 0 R>>\nstartxref\n${table}\n%%EOF`;
  return new TextEncoder().encode(file);
}
