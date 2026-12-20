import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { BillCheck } from "../components/BillCheck.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <BillCheck />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
