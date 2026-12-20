import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { StatePanels } from "../components/StatePanels.tsx";
import "../theme/theme.css";
import "../theme/map.css";

export const page = <Shell>
    <StatePanels />
  </Shell>;
startSite(page);
