import { startSite } from "../components/SiteFrame.tsx";
import { BundleGate, districtIntro } from "../components/BundleGate.tsx";
import { ChamberView } from "../components/ChamberView.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <BundleGate page="The chamber view">{(b) => <><h1>Chamber view: {b.manifest.state} House and Senate</h1><p>{districtIntro(b)}</p><ChamberView bundle={b} /></>}</BundleGate>
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
