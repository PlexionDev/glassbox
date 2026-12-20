import { startSite } from "../components/SiteFrame.tsx";
import { Shell } from "../components/Shell.tsx";
import { Presenter } from "../components/Presenter.tsx";
import "../theme/theme.css";
import siteStyles from "../theme/site.css?inline";
import "../theme/check-present.css";

export const page = <Shell>
    <Presenter />
  </Shell>;
export const styles = siteStyles;
startSite(page, styles);
