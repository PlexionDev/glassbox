/**
 * The home page (/): the guided answer, as before D-437 (D-453). Links shared while the 3D map was the home page
 * (/?state=..&bill=.., D-437) are sent to its own page, /3d-map/, with their address intact.
 */
import { createRoot } from "react-dom/client";
import { GuidedAnswer } from "../components/GuidedAnswer.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";

const BASE = import.meta.env.BASE_URL;
const q = new URLSearchParams(window.location.search);
if (!q.has("choice") && ["bill", "level", "area", "flat", "view"].some((k) => q.has(k))) {
  window.location.replace(`${BASE}3d-map/${window.location.search}${window.location.hash}`);
} else {
  createRoot(document.getElementById("root")!).render(
    <Shell>
      <GuidedAnswer />
    </Shell>,
  );
}
