import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { ForecastLog } from "../components/ForecastLog.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <ForecastLog />
  </Shell>,
);
