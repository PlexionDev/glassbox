import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { TownPage } from "../components/town/TownPage.tsx";
import "../theme/theme.css";
import "../theme/site.css";
import "../theme/town.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <TownPage />
  </Shell>,
);
