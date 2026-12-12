/**
 * The home page (/): the 3D map (FrontDoor), home again by Paul's ruling of 2026-12-10 (front lane, D-4xx), with no site
 * header (its links are under More in the map's control card). The guided answer is at /guided/. A guided-answer link
 * shared while it was the home page (/?state=..&choice=.., D-453) is sent there with its address intact.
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
    <Shell siteNav={false}>
      <FrontDoor />
    </Shell>,
  );
}
