import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { ClaimCheck } from "../components/ClaimCheck.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";
import "../theme/check-present.css";

export const page = <Shell>
    <ClaimCheck />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
