/**
 * The site's main pages, in menu order: the light header's plain links on every page (Shell.tsx), the plain links
 * above the workspace (Workspace.tsx) and the More menu in the home map's control card (hero/FrontDoor.tsx), so they
 * never drift. Paths are relative to the app's base; "" is the home page. Front lane (D-4xx, Paul 2026-12-10): the
 * home page is the 3D map again and comes first; the guided answer is at guided/ (its page since D-437); the order of
 * the rest is kept. D-532: "Methods and evidence" follows the test record (the evidence tables behind the reform figures).
 * the rest is kept. D-540 (coordinator, 2026-12-12): "Your town", the constituent page, after the guided answer.
 */
export const SITE_LINKS: [string, string][] = [
  ["", "3D map"],
  ["guided/", "Guided answer"],
  ["town/", "Your town"],
  ["compare/", "Compare reforms"],
  ["chamber/", "Chamber view"],
  ["map/", "District map"],
  ["national/", "National map"],
  ["states/", "State data"],
  ["scorecard/", "Test record"],
  ["record/", "Promise and delivery"],
  ["new-bills/", "New bills"],
  ["methods/", "Methods and evidence"],
  ["check/", "Check a number"],
  ["present/", "Presenter mode"],
  ["workspace/", "Workspace"],
];
