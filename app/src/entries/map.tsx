import { createRoot } from "react-dom/client";
import { BundleGate, districtIntro } from "../components/BundleGate.tsx";
import { readParam, stateFolder } from "../components/url.ts";
import { DistrictMap } from "../components/DistrictMap.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/map.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <BundleGate>{(b) => <><h1>District map: {b.manifest.state} House and Senate</h1><p>{districtIntro(b)}</p><DistrictMap bundle={b} stateAbbr={stateFolder(readParam("state")).toUpperCase()} /></>}</BundleGate>
  </Shell>,
);
