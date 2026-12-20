import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { Methods } from "../components/Methods.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";
import "../theme/economic-evidence.css";
import "../theme/evidence-lab.css";

export const page = <Shell>
    <Methods />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
