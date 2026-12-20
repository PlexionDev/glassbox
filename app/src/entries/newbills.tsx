import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { FirstReadingPage } from "../components/FirstReading.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <FirstReadingPage />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
