/** The guided answer at /guided/ (D-437), kept so links from then still open it; the same page as the home page, / (D-453). */
import { startSite } from "../components/SiteFrame.tsx";
import { GuidedAnswer } from "../components/GuidedAnswer.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";

export const page = <Shell>
    <GuidedAnswer />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
