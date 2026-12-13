import { createRoot } from "react-dom/client";
import { BillReaderPage } from "../components/BillReaderPage.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/site.css";
// the paste box, lever list and flags share the workspace's upload styles
import "../theme/workspace.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <BillReaderPage />
  </Shell>,
);
