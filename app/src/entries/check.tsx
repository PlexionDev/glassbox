import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { ClaimCheck } from "../components/ClaimCheck.tsx";
import "../theme/theme.css";
import "../theme/site.css";
import "../theme/check-present.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <ClaimCheck />
  </Shell>,
);
