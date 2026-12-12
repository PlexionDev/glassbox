import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { DataValuePage } from "../components/DataValue.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <DataValuePage />
  </Shell>,
);
