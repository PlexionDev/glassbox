import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { PromisePage } from "../components/PromisePage.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <PromisePage />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
