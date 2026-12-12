import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { Methods } from "../components/Methods.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <Methods />
  </Shell>,
);
