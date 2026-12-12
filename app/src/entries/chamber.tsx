import { createRoot } from "react-dom/client";
import { BundleGate, districtIntro } from "../components/BundleGate.tsx";
import { ChamberView } from "../components/ChamberView.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <BundleGate page="The chamber view">{(b) => <><h1>Chamber view: {b.manifest.state} House and Senate</h1><p>{districtIntro(b)}</p><ChamberView bundle={b} /></>}</BundleGate>
  </Shell>,
);
