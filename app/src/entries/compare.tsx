import { createRoot } from "react-dom/client";
import { Compare } from "../components/Compare.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <Compare />
  </Shell>,
);
