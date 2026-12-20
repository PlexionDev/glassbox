import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { ForecastLog } from "../components/ForecastLog.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <ForecastLog />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
