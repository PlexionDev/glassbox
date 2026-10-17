import { createRoot } from "react-dom/client";
import { BundleGate } from "../components/BundleGate.tsx";
import { DistrictMap } from "../components/DistrictMap.tsx";
import { Shell } from "../components/Shell.tsx";
import "../styles.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <h1>District map</h1>
    <BundleGate>{(b) => <DistrictMap bundle={b} />}</BundleGate>
  </Shell>,
);
