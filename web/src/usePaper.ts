import { useEffect, useMemo, useState } from "react";
import type { Api } from "./api";
import { type Box, type Doubt, type Places, type Sheet, doubts, locate } from "./find";
import type { Paper } from "./paper";
import { soon } from "./soon";
import type { Field, Invoice, Reading } from "./types";

// Lo que el servidor no quiso ni abrir, tampoco se abre acá.
const TOO_MUCH = ["too_big", "too_long", "too_slow"];

/** Todos los lugares de un dato, sin importar si son varios valores. */
export const spots = (places: Places | null, field: Field): Box[] => places?.[field].flat() ?? [];

export interface Papers {
  sheets: Sheet[];
  urls: Record<number, string>; // las hojas ya dibujadas, como imágenes
  failed: boolean; // no se puede abrir: roto, con clave
  places: Places | null;
  doubts: Doubt[]; // lo que no se pudo ver en el papel
  looked: boolean; // ya se miró: antes de eso, que no haya dudas no quiere decir nada
}

/** El PDF de una factura: lo abre, dibuja las hojas que hacen falta y busca los datos. */
export function usePaper(
  api: Api,
  { id, problem }: Pick<Invoice, "id" | "problem">,
  reading: Reading,
  wanted: number,
): Papers {
  const skip = TOO_MUCH.includes(problem ?? "");
  const [paper, setPaper] = useState<Paper | null>(null);
  const [failed, setFailed] = useState(skip);
  const [urls, setUrls] = useState<Record<number, string>>({});
  const [look, setLook] = useState<{ places: Places; found: Doubt[] }>();

  useEffect(() => {
    if (skip) return;
    let here = true;
    let opened: Paper | undefined;
    const opening = (async () => {
      const [data, { Paper, browser }] = await Promise.all([api.pdf(id), import("./paper")]);
      opened = await Paper.open(data, await browser());
      if (here) setPaper(opened);
      else opened.close();
    })();
    soon(opening).catch(() => here && setFailed(true));
    return () => {
      here = false;
      opened?.close();
    };
  }, [api, id, skip]);

  useEffect(() => {
    if (!paper) return;
    let here = true;
    let url = "";
    soon(paper.image(wanted))
      .then((image) => {
        if (!here) return;
        url = URL.createObjectURL(image);
        setUrls((all) => ({ ...all, [wanted]: url }));
      })
      .catch(() => here && setFailed(true));
    return () => {
      here = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [paper, wanted]);

  // `reading` es otra cada vez que se escribe: se busca de nuevo solo si dice otra cosa.
  const said = JSON.stringify(reading);
  const places = useMemo(
    () => (paper ? locate(paper.sheets, JSON.parse(said) as Reading) : null),
    [paper, said],
  );
  useEffect(() => {
    if (!paper || !places) return;
    let here = true;
    const looking = doubts(JSON.parse(said) as Reading, places, (sheet) => paper.draw(sheet));
    soon(looking).then(
      (found) => here && setLook({ places, found }),
      () => here && setFailed(true),
    );
    return () => {
      here = false;
    };
  }, [paper, places, said]);

  return {
    sheets: paper?.sheets ?? [],
    urls,
    failed,
    places,
    doubts: failed ? [{ why: "undrawn" }] : (look?.found ?? []),
    looked: failed || (look !== undefined && look.places === places),
  };
}
