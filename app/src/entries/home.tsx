/**
 * The front door (/, D-437): the 3D map intro inside the site menu. Old guided-answer links (/?state=..&choice=..,
 * shared before the guided answer moved to /guided/) are sent there with their address intact.
 */
import { createRoot } from "react-dom/client";
import { FrontDoor } from "../components/hero/FrontDoor.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/national.css";
import "../theme/fiscal.css";
import "../theme/hero.css";

const BASE = import.meta.env.BASE_URL;
if (new URLSearchParams(window.location.search).has("choice")) {
  window.location.replace(`${BASE}guided/${window.location.search}${window.location.hash}`);
} else {
  createRoot(document.getElementById("root")!).render(
    <Shell>
      <FrontDoor />
    </Shell>,
  );
}
