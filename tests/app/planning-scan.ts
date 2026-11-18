// D-432: the strings a built page can show from its pages and data (HTML text; JSON values), and those that carry an
// internal planning reference. Used by build.test.ts on app/dist. Script text is checked at its source instead
// (tests/app/no-codes-on-screen.test.ts, component text) and in the browser (tools/f5_live_check.ts), since minified
// scripts hold names and library code that are never shown.
import { PLANNING } from "../../app/lib/plain.ts";

function strings(x: unknown, out: string[] = []): string[] {
  if (typeof x === "string") out.push(x);
  else if (Array.isArray(x)) for (const v of x) strings(v, out);
  else if (x && typeof x === "object") for (const v of Object.values(x)) strings(v, out);
  return out;
}
export function distPlanningHits(files: [name: string, text: string][]): string[] {
  const hits: string[] = [];
  for (const [name, text] of files) {
    if (!PLANNING.test(text)) continue;
    const shown = name.endsWith(".json") ? strings(JSON.parse(text))
      : text.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<!--[\s\S]*?-->/g, " ").split(/<[^>]*>/).concat([...text.matchAll(/\b(?:content|alt|title)="([^"]*)"/g)].map((m) => m[1]!));
    for (const s of shown) if (/\s/.test(s) && PLANNING.test(s)) hits.push(`${name}: ${s.slice(0, 200)}`);
  }
  return hits;
}
