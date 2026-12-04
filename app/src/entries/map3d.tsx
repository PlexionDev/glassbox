/**
 * The 3D map intro (/3d-map/, D-437; the home page from D-437 until D-453, when Paul put the guided answer back as
 * the home page and gave the map its own page). It sits inside the same light site header as every other page.
 */
import { createRoot } from "react-dom/client";
import { FrontDoor } from "../components/hero/FrontDoor.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/national.css";
import "../theme/fiscal.css";
import "../theme/hero.css";
import "../theme/three-d-map-dark.css"; // D-454: the dark values of the shared tokens, for this page only

createRoot(document.getElementById("root")!).render(
  <Shell>
    <FrontDoor />
  </Shell>,
);
