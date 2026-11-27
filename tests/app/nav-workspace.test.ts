// D-436: the workspace is reachable from the rest of the site and the rest of the site from the workspace. The site
// menu lists it first; the guided answer links into it carrying the state, the bill or reform and the economy; its
// header carries the same menu back; the landing's states line names the states and promises no more.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { SITE_LINKS } from "../../app/src/components/siteLinks.ts";
import { POLICIES_BY_STATE, parseView, workspaceLink } from "../../app/lib/workspace.ts";

const APP = join(import.meta.dirname, "..", "..", "app");
const src = (...p: string[]) => readFileSync(join(APP, ...p), "utf8");

test("the site menu: the workspace first, then every page that was there, each built into the app", () => {
  assert.deepEqual(SITE_LINKS.map(([, l]) => l), ["Workspace", "Guided answer", "Compare reforms", "Chamber view", "District map", "National map", "State data", "Test record"]);
  assert.deepEqual(SITE_LINKS[0], ["workspace/", "Workspace"]);
  const vite = src("vite.config.ts");
  for (const [path] of SITE_LINKS) if (path) assert.ok(vite.includes(`"${path}index.html"`), `${path} is in the build`);
  assert.match(src("src", "components", "Shell.tsx"), /SITE_LINKS\.map/);
  assert.match(src("src", "components", "workspace", "SiteMenu.tsx"), /SITE_LINKS\.map/);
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
  // states the workspace does not cover get no workspace link (the guided answer sends them to the national map)
  for (const st of ["IN", "KS", "OK"]) assert.equal(workspaceLink(st, "adu", "typical"), null);
  const g = src("src", "components", "GuidedAnswer.tsx");
  assert.match(g, /Open in the workspace/);
  assert.match(g, /national\/\?show=/);
});

test("the workspace header: the logo goes home and the site menu sits beside it", () => {
  const w = src("src", "components", "workspace", "Workspace.tsx");
  assert.match(w, /<SiteMenu state=\{st\} \/>/);
  assert.doesNotMatch(w, /role="img" aria-label="Glassbox"/);
  const m = src("src", "components", "workspace", "SiteMenu.tsx");
  assert.match(m, /className="ws-logo" href=/);
  assert.match(m, /Escape/);
});

test("the landing's states line names the states and promises nothing more", () => {
  const g = src("src", "components", "GuidedAnswer.tsx");
  assert.doesNotMatch(g, /More states are added/);
  assert.doesNotMatch(g, /States in this build/);
  assert.match(g, /Bill and reform results are here for \{andList\(index\.states/);
  assert.match(g, /national map<\/a> shows its current-law path/);
});
