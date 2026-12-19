// a11y lane (D-456 in docs/DECISIONS.md, to be renumbered at merge): the keyboard and screen-reader check of every page (docs/ACCESSIBILITY-CHECK.md), locked in.
// The full check ran in a browser on the built app; these tests hold the parts that can regress without anyone
// noticing: colour contrast of the light tokens (WCAG AA), the map containers' roles and their text equivalents,
// pressed-button toggles, the Find dialog's focus, announced status changes, the district members panel (never blank)
// and the site links that reach every page from the home page (the 3D map), the guided answer and the workspace. No network, no browser.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { SITE_LINKS } from "../../app/src/components/siteLinks.ts";
import { membersFor, type MembersFile } from "../../app/lib/members.ts";

const APP = join(import.meta.dirname, "..", "..", "app");
const src = (...p: string[]) => readFileSync(join(APP, ...p), "utf8");

// ---------------------------------------------------------------- contrast (WCAG 2.1 relative luminance)
function lum(hex: string): number {
  const h = hex.replace("#", "");
  const c = [0, 2, 4].map((i) => Number.parseInt(h.slice(i, i + 2), 16) / 255).map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0]! + 0.7152 * c[1]! + 0.0722 * c[2]!;
}
export function contrast(a: string, b: string): number {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => p - q);
  return (y! + 0.05) / (x! + 0.05);
}
/** The light tokens: every `--name: #hex` in tokens.css (which holds no dark block since D-454). */
function lightTokens(): Record<string, string> {
  const css = src("src", "theme", "tokens.css");
  assert.doesNotMatch(css, /prefers-color-scheme:\s*dark/, "tokens.css holds the light values only");
  return Object.fromEntries([...css.matchAll(/(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b/g)].map((m) => [m[1]!, m[2]!.toLowerCase()]));
}
const WHITE = "#ffffff";

test("text colours on the light site meet WCAG AA (4.5:1) on the backgrounds they are drawn on", () => {
  const t = lightTokens();
  const pairs: [string, string, string][] = [
    ["--color-fg", "--color-bg", "body text"],
    ["--color-muted", "--color-bg", "small and note text"],
    ["--color-muted", "--color-surface", "small text in panels"],
    ["--color-accent", "--color-bg", "links"],
    ["--color-notice-fg", "--color-notice-bg", "notices"],
    ["--color-error", "--color-bg", "errors"],
    ["--hero-ink", "--hero-page", "workspace text"],
    ["--hero-ink-soft", "--hero-page", "workspace secondary text"],
    ["--hero-muted", "--hero-page", "workspace notes"],
    ["--hero-cobalt-text", "--hero-cobalt-soft", "the middle-estimate chip and badges"],
    ["--hero-primary-fg", "--hero-primary", "primary buttons"],
    ["--hero-primary-fg", "--hero-cobalt", "cobalt buttons"],
    ["--hero-badge-high-fg", "--hero-badge-high-bg", "high confidence badge"],
    ["--hero-badge-medium-fg", "--hero-badge-medium-bg", "medium confidence badge"],
    ["--hero-badge-low-fg", "--hero-badge-low-bg", "low confidence badge"],
  ];
  for (const [fg, bg, what] of pairs) {
    assert.ok(t[fg] && t[bg], `${fg} and ${bg} are light tokens`);
    const r = contrast(t[fg]!, t[bg]!);
    assert.ok(r >= 4.5, `${what}: ${fg} ${t[fg]} on ${bg} ${t[bg]} is ${r.toFixed(2)}:1, under 4.5:1`);
  }
  // text on the white cards
  for (const fg of ["--hero-ink", "--hero-ink-soft", "--hero-muted", "--hero-cobalt"]) {
    const r = contrast(t[fg]!, WHITE);
    assert.ok(r >= 4.5, `${fg} on a white card is ${r.toFixed(2)}:1`);
  }
  // notes sit on the workspace's tinted panels too (the darkest measured in the browser check was #ebedf0)
  for (const bg of ["#ebedf0", t["--hero-cobalt-soft"]!, t["--color-surface-strong"]!]) assert.ok(contrast(t["--hero-muted"]!, bg) >= 4.5, `--hero-muted on ${bg}`);
  // the chip's text is the contrast-safe token, not the plain cobalt (4.2:1 there)
  assert.match(src("src", "theme", "hero.css"), /\.hero-range-pill \{[^}]*color: var\(--hero-cobalt-text\)/);
  // D-561 (UI redesign): the darker plum cobalt passes on its soft tint too; the chip keeps the contrast-safe token
  assert.ok(contrast(t["--hero-cobalt-text"]!, t["--hero-cobalt-soft"]!) >= contrast(t["--hero-cobalt"]!, t["--hero-cobalt-soft"]!), "the chip's token is at least as dark as the plain cobalt");
});

test("focus is visible: every stylesheet a page loads draws a focus ring of at least 3:1", () => {
  const t = lightTokens();
  assert.ok(contrast(t["--color-focus"]!, t["--color-bg"]!) >= 3);
  assert.ok(contrast(t["--hero-focus-ring"]!, t["--hero-page"]!) >= 3);
  assert.ok(contrast(t["--hero-focus-ring"]!, WHITE) >= 3);
  for (const f of ["theme.css", "workspace.css", "hero.css", "outputs-page.css"]) assert.match(src("src", "theme", f), /:focus-visible \{ outline: [23]px solid/, `${f} draws a focus ring`);
  // the map canvas is focusable; its ring is drawn inside its edge, where the map box does not clip it
  for (const f of ["theme.css", "workspace.css", "hero.css"]) assert.match(src("src", "theme", f), /\.maplibregl-canvas:focus-visible \{ outline: 3px solid [^;]+; outline-offset: -\d+px; \}/, f);
});

// ---------------------------------------------------------------- roles, names and text equivalents
function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? files(p) : /\.tsx$/.test(n) ? [p] : [];
  });
}
const COMPONENTS = files(join(APP, "src", "components"));

test("maps: the container is a labelled group naming the text equivalent, and the focusable canvas gets its own name", () => {
  for (const [f, cls] of [["hero/FrontDoor.tsx", "hero-map"], ["DistrictMap.tsx", "map-canvas"], ["workspace/WorkspaceMap.tsx", "ws-map"]] as const) {
    const s = src("src", "components", f);
    assert.match(s, new RegExp(`className="${cls}" role="group"`), `${f}: map container is a labelled group (a focusable canvas inside role="img" is hidden from screen readers)`);
    assert.match(s, /labelCanvas\(m\)/, `${f}: the canvas is named`);
  }
  const a = src("src", "components", "mapA11y.ts");
  assert.match(a, /aria-label", MAP_KEYS/);
  assert.match(a, /arrow keys pan, plus and minus zoom/);
  // each map's figures are in text on its page: the district table, the Find list, the workspace's area list
  assert.match(src("src", "components", "DistrictMap.tsx"), /<table className="data-table">/);
  assert.match(src("src", "components", "hero", "HeroDialogs.tsx"), /export function FindDialog/);
  assert.match(src("src", "components", "NationalMap.tsx"), /role="listbox" aria-label="States"/);
});

test("every chart and picture has a text alternative, and no plain div or span carries an aria-label without a role", () => {
  for (const f of COMPONENTS) {
    const rel = relative(APP, f);
    const s = readFileSync(f, "utf8");
    for (const m of s.matchAll(/<svg\b[^>]*>/g)) assert.ok(/aria-label=|aria-labelledby=|aria-hidden=/.test(m[0]), `${rel}: an svg without a text alternative`);
    for (const m of s.matchAll(/<svg\b[^>]*role="img"[^>]*>/g)) assert.ok(/aria-label=|aria-labelledby=/.test(m[0]), `${rel}: an svg image without a name`);
    for (const m of s.matchAll(/<img\b[^>]*>/g)) assert.match(m[0], /\balt=/, `${rel}: an img without alt`);
    for (const m of s.matchAll(/<(div|span)\b[^>]*aria-label=[^>]*>/g)) assert.match(m[0], /\brole=/, `${rel}: a ${m[1]} with aria-label and no role (the name is ignored)`);
  }
});

test("toggles are pressed buttons, not radios without arrow keys", () => {
  const s = src("src", "components", "hero", "FrontDoor.tsx");
  assert.doesNotMatch(s, /role="radio"/);
  assert.match(s, /aria-pressed=\{level === l\.id\}/);
  assert.match(src("src", "theme", "hero.css"), /\.hero-toggle button\[aria-pressed="true"\]/);
});

test("Find a district opens in its search box (a space typed on the Close button closed it) and announces the matches", () => {
  const s = src("src", "components", "hero", "HeroDialogs.tsx");
  assert.match(s, /useEffect\(\(\) => \{ if \(open\) input\.current\?\.focus\(\); \}, \[open\]\);/);
  assert.match(s, /ref=\{input\} aria-controls="find-list"/);
  assert.match(s, /role="status">\{list\.length/);
});

test("status changes that matter are announced", () => {
  assert.match(src("src", "components", "Compare.tsx"), /className="visually-hidden" role="status">\{chosen\.length < 2/);
  assert.match(src("src", "components", "workspace", "Workspace.tsx"), /id="ws-answer-title"[^>]*aria-live="polite"/);
  assert.match(src("src", "components", "hero", "FrontDoor.tsx"), /className="hero-status"[^>]*aria-live="polite"/);
  assert.match(src("src", "components", "hero", "FrontDoor.tsx"), /className="hero-area hero-card"[^>]*aria-live="polite"/);
  // hover readings are for the mouse only; they are not read out on every pointer move
  assert.match(src("src", "components", "hero", "FrontDoor.tsx"), /role=\{tip\.pinned \? "status" : undefined\} aria-hidden=\{tip\.pinned \? undefined : true\}/);
  // the workspace loads no theme.css, so it defines the screen-reader-only class itself
  assert.match(src("src", "theme", "workspace.css"), /\.visually-hidden \{ position: absolute;/);
});

// ---------------------------------------------------------------- the district members panel
test("picking a House or Senate district shows its members in every district panel", () => {
  const fd = src("src", "components", "hero", "FrontDoor.tsx");
  assert.match(fd, /<DistrictMembers [^>]*chamber=\{level\} districtId=\{picked\}/, "the 3D map's district reading");
  assert.match(fd, /level !== "counties" && <DistrictMembers/);
  assert.match(src("src", "components", "DistrictMap.tsx"), /<DistrictMembers [^>]*districtId=\{selected\}/, "the district map's panel");
  assert.match(src("src", "components", "workspace", "Workspace.tsx"), /<DistrictMembers /, "the workspace");
  assert.match(src("src", "entries", "map.tsx"), /stateAbbr=\{stateFolder\(readParam\("state"\)\)\.toUpperCase\(\)\}/);
  assert.match(src("src", "components", "StatePanels.tsx"), /<DistrictMap bundle=\{b\} stateAbbr=\{p\.abbr\} \/>/);
});

test("the members panel is never blank: loading, unreadable, vacant and withheld names are said plainly", () => {
  const s = src("src", "components", "DistrictMembers.tsx");
  for (const phrase of ["Reading the member record for", "The member record could not be read, so no member is shown for", "No current member is listed for", "Name not shown here; read it on the official page"]) assert.ok(s.includes(phrase), phrase);
  assert.match(s, /opens in a new tab/);
  assert.doesNotMatch(s.replace(/\/\*[\s\S]*?\*\//g, ""), /\bparty\b|\bvotes?\b/i, "no party or vote on screen");
});

test("every Pennsylvania House and Senate district in the district bundle has a named member in the committed record", () => {
  const m = JSON.parse(src("public", "bundles", "members", "pa.json")) as MembersFile;
  const ds = JSON.parse(src("public", "bundles", "pa", "districts", "districts.json")) as { district: string; chamber: "house" | "senate" }[];
  assert.equal(ds.filter((d) => d.chamber === "house").length, 203);
  assert.equal(ds.filter((d) => d.chamber === "senate").length, 50);
  const missing = ds.filter((d) => !membersFor(m, d.chamber, d.district).some((x) => x.name));
  assert.deepEqual(missing, [], "a district with no named member would show the vacant line");
  // the 3D map's district ids are the same three-digit ids
  const geo = JSON.parse(src("public", "hero", "geo.json")) as { districts: Record<"house" | "senate", { features: { properties: { id: string } }[] }> };
  for (const ch of ["house", "senate"] as const) for (const f of geo.districts[ch].features) assert.ok(membersFor(m, ch, f.properties.id).length > 0, `${ch} ${f.properties.id}`);
});

// ---------------------------------------------------------------- reachability
test("from the home page (the 3D map), the guided answer and the workspace every page is one link away", () => {
  const need = ["3D map", "Guided answer", "Compare reforms", "Chamber view", "District map", "National map", "State data", "Test record"];
  const labels = SITE_LINKS.map(([, l]) => l);
  for (const n of need) assert.ok(labels.includes(n), n);
  // front lane (Paul, 2026-12-10): the map page has no site header; its control card lists SITE_LINKS under More, a
  // disclosure the keyboard opens (Escape closes it and returns focus); other pages keep the light header (Shell)
  assert.match(src("src", "entries", "home.tsx"), /<Shell siteNav=\{false\}>/);
  assert.match(src("src", "entries", "guided.tsx"), /<Shell>/);
  const fd = src("src", "components", "hero", "FrontDoor.tsx");
  assert.match(fd, /<details className="hero-links"[^\n]*\n\s*<summary className="hero-btn hero-btn-ghost">More<\/summary>\s*<nav aria-label="Main" className="hero-links-menu hero-card">\s*<ul>\s*\{SITE_LINKS\.map/);
  assert.match(fd, /e\.key === "Escape"/);
  // D-561 (UI redesign): one shared header (SiteHeader) on the workspace and every Shell page (not the home map, D-453);
  // its More disclosure lists every SITE_LINKS page (Escape closes it and returns focus to its summary)
  const sh = src("src", "components", "SiteHeader.tsx");
  assert.match(sh, /<details ref=\{menu\} className="atlas-more"[^\n]*\n\s*<summary>More<\/summary>/);
  assert.match(sh, /event\.key !== "Escape"/);
  const grouped = new Set([...sh.matchAll(/\["(?:Explore|Policy|Evidence)", \[([^\]]*)\]\]/g)].flatMap((m) => [...m[1]!.matchAll(/"([^"]*)"/g)].map((x) => x[1]!)));
  for (const [path, label] of SITE_LINKS) assert.ok(grouped.has(path), `${label} is under More`);
  assert.doesNotMatch(fd, /SiteHeader/, "no site top bar on the home map (D-453)");
  assert.match(src("src", "components", "Shell.tsx"), /\{siteNav && <SiteHeader query=\{q\} \/>\}/);
  assert.match(src("src", "components", "workspace", "Workspace.tsx"), /<SiteHeader query=/);
  assert.match(src("src", "components", "Shell.tsx"), /className="skip-link" href="#main"/);
});
