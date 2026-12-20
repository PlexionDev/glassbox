import { startSite } from "../components/SiteFrame.tsx";
import { Compare } from "../components/Compare.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <Compare />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
