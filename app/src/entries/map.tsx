import { startSite } from "../components/SiteFrame.tsx";
import { BundleGate, districtIntro } from "../components/BundleGate.tsx";
import { readParam, stateFolder } from "../components/url.ts";
import { DistrictMap } from "../components/DistrictMap.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/map.css";

export const page = <Shell>
    <BundleGate>{(b) => <><h1>District map: {b.manifest.state} House and Senate</h1><p>{districtIntro(b)}</p><DistrictMap bundle={b} stateAbbr={stateFolder(readParam("state")).toUpperCase()} /></>}</BundleGate>
  </Shell>;
startSite(page);
