/**
 * The site's main pages, in menu order (D-436): one list for the Shell's menu and the workspace's site menu, so the two
 * never drift. Paths are relative to the app's base; "" is the home page (the front door, D-437; the guided answer is at guided/).
 */
export const SITE_LINKS: [string, string][] = [
  ["workspace/", "Workspace"],
  ["guided/", "Guided answer"],
  ["compare/", "Compare reforms"],
  ["chamber/", "Chamber view"],
  ["map/", "District map"],
  ["national/", "National map"],
  ["states/", "State data"],
  ["scorecard/", "Test record"],
];
