// app/public/robots.txt (D-188): landing and explanatory pages crawlable; data bundles, downloads and generated
// documents not; named AI crawlers have their own group. Matching follows RFC 9309 (longest rule wins, Allow on a tie).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const TEXT = readFileSync(join(import.meta.dirname, "..", "..", "app", "public", "robots.txt"), "utf8");
type Rule = { allow: boolean; path: string };

function groups(text: string): Map<string, Rule[]> {
  const out = new Map<string, Rule[]>();
  let agents: string[] = [];
  let inRules = false;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.replace(/#.*$/, "").trim();
    const m = /^([A-Za-z-]+)\s*:\s*(.*)$/.exec(line);
    if (!m) continue;
    const [key, value] = [(m[1] ?? "").toLowerCase(), (m[2] ?? "").trim()];
    if (key === "user-agent") {
      if (inRules) agents = [];
      inRules = false;
      agents.push(value.toLowerCase());
      if (!out.has(value.toLowerCase())) out.set(value.toLowerCase(), []);
    } else if (key === "allow" || key === "disallow") {
      inRules = true;
      for (const a of agents) out.get(a)!.push({ allow: key === "allow", path: value });
    }
  }
  return out;
}

function matches(pattern: string, path: string): boolean {
  const anchored = pattern.endsWith("$");
  const body = (anchored ? pattern.slice(0, -1) : pattern).split("*").map((s) => s.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*");
  return new RegExp(`^${body}${anchored ? "$" : ""}`).test(path);
}

function allowed(agent: string, path: string): boolean {
  const g = groups(TEXT);
  const rules = g.get(agent.toLowerCase()) ?? g.get("*")!;
  let best: Rule | null = null;
  for (const r of rules) {
    if (r.path === "" || !matches(r.path, path)) continue;
    if (!best || r.path.length > best.path.length || (r.path.length === best.path.length && r.allow)) best = r;
  }
  return best ? best.allow : true;
}

const HEAVY = ["/bundles/pa/districts/index.json", "/fixtures/frozen-run-fixture/run.json", "/downloads/pa.zip", "/bulk/glassbox-app-bundles.tar.zst",
  "/briefs/pa-hb2186.pdf", "/generated/brief.html", "/bills/starter-bill.docx", "/exports/district-12.pdf", "/api/generate", "/any/report.pdf", "/x/table.parquet"];
const PAGES = ["/", "/compare/", "/chamber/", "/map/"];

test("search crawlers may read the pages but not the data, downloads or generated documents", () => {
  for (const ua of ["Googlebot", "Bingbot", "DuckDuckBot"]) {
    for (const p of PAGES) assert.ok(allowed(ua, p), `${ua} ${p}`);
    for (const p of HEAVY) assert.ok(!allowed(ua, p), `${ua} ${p}`);
  }
});

test("named AI crawlers are listed and kept to the landing and explanatory pages", () => {
  const g = groups(TEXT);
  for (const ua of ["GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "PerplexityBot", "Bytespider", "Amazonbot", "meta-externalagent", "Applebot-Extended"]) {
    assert.ok(g.has(ua.toLowerCase()), ua);
    for (const p of PAGES) assert.ok(allowed(ua, p), `${ua} ${p}`);
    for (const p of [...HEAVY, "/assets/index-abc123.js", "/anything-else"]) assert.ok(!allowed(ua, p), `${ua} ${p}`);
  }
});
