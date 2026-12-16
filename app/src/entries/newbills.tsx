import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { FirstReadingPage } from "../components/FirstReading.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <FirstReadingPage />
  </Shell>,
);
