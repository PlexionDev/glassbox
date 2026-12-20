// D-436: the workspace is reachable from the rest of the site and the rest of the site from the workspace. The guided
// answer links into it carrying the state, the bill or reform and the economy; the landing's states line names the
// states and promises no more. D-453: the D-436 site menu is gone; the light header keeps its pre-D-436 links in their
// order, the workspace and the 3D map follow them, and the workspace shows the same list as plain links above its bar.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { SITE_LINKS } from "../../app/src/components/siteLinks.ts";
import { POLICIES_BY_STATE, parseView, workspaceLink } from "../../app/lib/workspace.ts";

const APP = join(import.meta.dirname, "..", "..", "app");
const src = (...p: string[]) => readFileSync(join(APP, ...p), "utf8");

test("the site links: the home page (the 3D map, front lane) first, then the pages from before D-436 in their order and the workspace, each built into the app", () => {
  assert.deepEqual(SITE_LINKS.map(([, l]) => l), ["3D map", "Guided answer", "Your town", "Compare reforms", "Chamber view", "District map", "National map", "State data", "Test record", "Promise and delivery", "New bills", "Methods and evidence", "Verify a claim", "Presenter mode", "Workspace"]);
  assert.deepEqual(SITE_LINKS[0], ["", "3D map"], "the home page is the 3D map again (front lane, Paul 2026-12-10)");
  assert.ok(SITE_LINKS.some(([p, l]) => p === "guided/" && l === "Guided answer"));
  // D-540 (coordinator, 2026-12-12): the constituent town page is a deliberate addition to the menu
  assert.ok(SITE_LINKS.some(([p, l]) => p === "town/" && l === "Your town"));
  assert.ok(SITE_LINKS.some(([p, l]) => p === "workspace/" && l === "Workspace"));
  const vite = src("vite.config.ts");
  for (const [path] of SITE_LINKS) if (path) assert.ok(vite.includes(`"${path}index.html"`), `${path} is in the build`);
  // Pages supply the active selection to the persistent header.
  assert.match(src("src", "components", "SiteHeader.tsx"), /new Map<string, string>\(SITE_LINKS\)/);
  const frame = src("src", "components", "SiteFrame.tsx");
  assert.match(frame, /<SiteHeader\b[^>]*query=\{/);
  assert.doesNotMatch(frame, /<SiteHeader\b[^>]*\bkey=/, "changing route must not remount the header");
  for (const page of ["home", "workspace", "compare", "methods", "check", "guided"]) {
    const entry = src("src", "entries", page + ".tsx");
    assert.match(entry, /import \{ startSite \} from "\.\.\/components\/SiteFrame\.tsx"/, page);
    assert.match(entry, /startSite\(page(?:, styles)?\)/, page);
    assert.doesNotMatch(entry, /createRoot\(/, page + " must use the shared root");
  }
  for (const file of ["hero/FrontDoor.tsx", "workspace/Workspace.tsx"]) {
    const page = src("src", "components", file);
    assert.match(page, /selectionLinks\(BASE,/, file);
    assert.match(page, /<HeaderLinks\b[^>]*destinations=\{destinations\}/, file);
  }
});

test("the guided answer's link carries the state, the bill or reform and the economy, and the workspace reads them back", () => {
  for (const [st, ps] of Object.entries(POLICIES_BY_STATE)) {
    for (const p of ps) {
      for (const e of ["typical", "expansion", "downturn"] as const) {
        const l = workspaceLink(st, p, e)!;
        assert.equal(l.carried, true);
        const v = parseView(l.query, 2031);
        assert.equal(v.state, st); assert.equal(v.policy, p); assert.equal(v.economy, e); assert.equal(v.geo.kind, "state");
      }
    }
  }
  assert.equal(workspaceLink("PA", "hb2186", "downturn")!.query, "?state=PA&geo=state&policy=hb2186&economy=downturn");
  // a reform the workspace does not carry opens the state at current law, and says so
  const ss = workspaceLink("NH", "single_stair", "typical")!;
  assert.equal(ss.carried, false); assert.equal(parseView(ss.query, 2031).policy, "current");
  // D-535: every state with bill and reform results opens in the workspace (the senator's and funder's ask); Montana,
  // held back as a sealed test, gets no workspace link (the guided answer sends it to the national map)
  for (const st of ["IN", "KS", "OK"]) assert.equal(workspaceLink(st, "adu", "typical")!.query, `?state=${st}&geo=state&policy=adu`);
  assert.equal(workspaceLink("MT", "adu", "typical"), null);
  const g = src("src", "components", "GuidedAnswer.tsx");
  assert.match(g, /Open in the workspace/);
  assert.match(g, /national\/\?show=/);
});

test("the workspace header: the shared site header (D-561), whose logo goes home with the state kept", () => {
  const w = src("src", "components", "workspace", "Workspace.tsx");
  assert.ok(!existsSync(join(APP, "src", "components", "workspace", "SiteMenu.tsx")), "the D-436 site menu is gone");
  assert.doesNotMatch(w, /SiteMenu|<details className="ws-menu/);
  assert.match(w, /<HeaderLinks\b[^>]*query=\{stateQuery\(st\)\}/, "the workspace keeps the current state in the shared header");
  assert.match(w, /<HeaderLinks\b[^>]*query=\{stateQuery\(away\)\}/, "the fallback state chooser also keeps the requested state");
  assert.match(src("src", "components", "SiteHeader.tsx"), /<a\b(?=[^>]*href=\{BASE \+ query\})(?=[^>]*className="site-brand atlas-brand")(?=[^>]*aria-label="Glassbox, home")/);
  assert.doesNotMatch(src("src", "theme", "workspace.css"), /\.ws-menu/);
});

test("the landing's states line names the states and promises nothing more", () => {
  const g = src("src", "components", "GuidedAnswer.tsx");
  assert.doesNotMatch(g, /More states are added/);
  assert.doesNotMatch(g, /States in this build/);
  assert.match(g, /Bill and reform results are here for \{andList\(index\.states/);
  assert.match(g, /national map<\/a> shows its current-law path/);
});
