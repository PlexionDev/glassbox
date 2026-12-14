import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { Presenter } from "../components/Presenter.tsx";
import "../theme/theme.css";
import "../theme/site.css";
import "../theme/check-present.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <Presenter />
  </Shell>,
);
