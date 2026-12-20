import { startSite } from "../components/SiteFrame.tsx";
import { Workspace } from "../components/workspace/Workspace.tsx";
import "../theme/theme.css";
import workspaceStyles from "../theme/workspace.css?inline";

export const page = <Workspace />;
export const styles = workspaceStyles;
startSite(page, styles);
