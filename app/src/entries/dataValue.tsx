import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { DataValuePage } from "../components/DataValue.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <DataValuePage />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
