import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App, type AppProps } from "./App";
import { http } from "./api";
import "./styles.css";

const root = createRoot(document.getElementById("root") as HTMLElement);
const draw = (props: AppProps) =>
  root.render(
    <StrictMode>
      <App {...props} />
    </StrictMode>,
  );

// La demo es la misma página: cambia quién contesta.
if (import.meta.env.MODE === "demo") import("./recorded").then(({ demo }) => draw(demo));
else draw({ api: http });
