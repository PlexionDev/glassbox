import { createRoot } from "react-dom/client";
import { BundleGate } from "../components/BundleGate.tsx";
import { ChamberView } from "../components/ChamberView.tsx";
import { Shell } from "../components/Shell.tsx";
import "../styles.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <h1>Chamber view</h1>
    <BundleGate>{(b) => <ChamberView bundle={b} />}</BundleGate>
  </Shell>,
);
