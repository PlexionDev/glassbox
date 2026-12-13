import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { BillCheck } from "../components/BillCheck.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <BillCheck />
  </Shell>,
);
