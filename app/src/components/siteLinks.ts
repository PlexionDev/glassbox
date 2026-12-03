/**
 * The site's main pages, in menu order: the light header's plain links on every page (Shell.tsx) and the plain links
 * above the workspace (Workspace.tsx), so the two never drift. Paths are relative to the app's base; "" is the home page,
 * the guided answer (D-453; also at guided/ for links from D-437). The order before D-436 is kept; the workspace (D-436)
 * and the 3D map on its own page (D-453) follow it.
 */
export const SITE_LINKS: [string, string][] = [
  ["", "Guided answer"],
  ["compare/", "Compare reforms"],
  ["chamber/", "Chamber view"],
  ["map/", "District map"],
  ["national/", "National map"],
  ["states/", "State data"],
  ["scorecard/", "Test record"],
  ["workspace/", "Workspace"],
  ["3d-map/", "3D map"],
];
