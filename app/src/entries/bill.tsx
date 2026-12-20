import { startSite } from "../components/SiteFrame.tsx";
import { BillReaderPage } from "../components/BillReaderPage.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";
// the paste box, lever list and flags share the workspace's upload styles
import workspaceStyles from "../theme/workspace.css?inline";

export const page = <Shell>
    <BillReaderPage />
  </Shell>;
export const styles = siteStyles + "\n" + workspaceStyles;
startSite(page, styles);
