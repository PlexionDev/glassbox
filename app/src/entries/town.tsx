import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { TownPage } from "../components/town/TownPage.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";
import "../theme/town.css";

export const page = <Shell>
    <TownPage />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
