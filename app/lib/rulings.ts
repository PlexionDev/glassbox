/**
 * D-460 (states lane), Paul's rulings of 2026-12-10 after the judging panel: rules every answer bundle must keep.
 *
 *  - Missing middle, the fee response, parking and transit are never the headline and never in a ranking of effects.
 *    They stay as labeled scenarios.
 *  - Transit is never ranked as the largest effect.
 *  - Each of the four carries a plain label before its number. The wording is the labels lane's
 *    (app/display_rules.json confidence.validation.mechanisms[...].headline_caution); this file only checks that the
 *    phrase Paul required is present, it writes no label of its own.
 *
 * build-bundles.ts refuses to write a bundle that breaks these rules.
 */

/** Mechanisms that may never lead or be ranked. */
export const OFF_HEADLINE_MECHANISMS = ["missing_middle", "fees", "parking", "tod"] as const;

/** The phrase from Paul's wording that each of the four labels must contain (rulings of 2026-12-10, item 1). */
export const REQUIRED_LABEL_PHRASES: Record<(typeof OFF_HEADLINE_MECHANISMS)[number], string> = {
  missing_middle: "Treat the figure as an upper end",
  fees: "fails its check against published studies",
  // Lead correction (2026-12-10): the one direct US study is about transit; parking wording is not yet confirmed by Paul.
  parking: "no past reform to test against",
  tod: "no past reform to test against; the one direct US study found no effect",
};

/** Keys that would order effects by size. No bundle carries one. */
const RANK_KEY = /^(rank|ranking|ranked|rank_order|largest|biggest|order_by_size|sorted_by_size)$/i;
/** Text that calls transit the largest effect, in either order within one sentence. */
const TRANSIT_LARGEST = /\b(transit|station|tod)\b[^.]{0,80}\b(largest|biggest|ranks? first|ranked first)\b|\b(largest|biggest)\b[^.]{0,80}\b(transit|station)\b/i;

/** True when the text calls transit the largest effect. A sentence that states the rule ("transit is never ranked as the
 *  largest effect") is not a ranking: a match holding a negation is skipped (front lane, after the labels lane's ruling
 *  text reached the bundles). */
export function ranksTransitLargest(v: string): boolean {
  const re = new RegExp(TRANSIT_LARGEST.source, "gi");
  for (let m = re.exec(v); m; m = re.exec(v)) {
    if (!/\b(never|not|no)\b/i.test(m[0])) return true;
    re.lastIndex = m.index + 1;
  }
  return false;
}

type ChoiceLike = { id: string; mechanism?: string | null; headline_caution?: string | null; separate_lines?: { in_headline?: boolean }[] };
type BundleLike = { state_abbr?: string; choices: ChoiceLike[] };

function walk(v: unknown, path: string, out: string[]): void {
  if (typeof v === "string") {
    if (ranksTransitLargest(v)) out.push(`${path}: text ranks transit as the largest effect: "${v.slice(0, 120)}"`);
  } else if (Array.isArray(v)) {
    v.forEach((x, i) => walk(x, `${path}[${i}]`, out));
  } else if (v && typeof v === "object") {
    for (const [k, x] of Object.entries(v)) {
      if (RANK_KEY.test(k)) out.push(`${path}.${k}: a ranking of effects is not allowed in a bundle`);
      walk(x, `${path}.${k}`, out);
    }
  }
}

/**
 * Problems with a bundle under Paul's rulings of 2026-12-10. Empty when it complies.
 * requireLabels: also require the four labels (true for every state added by the rollout; the five earlier states
 * get it once the labels lane's wording is merged).
 */
export function rulingsProblems(a: BundleLike, opts: { requireLabels: boolean }): string[] {
  const out: string[] = [];
  const st = a.state_abbr ?? "?";
  const off = new Set<string>(OFF_HEADLINE_MECHANISMS);
  const first = a.choices[0];
  if (!first) out.push(`${st}: no choices, so no headline`);
  else if (off.has(first.mechanism ?? "")) out.push(`${st}: the headline (first choice, ${first.id}) is ${first.mechanism}, which may only be a labeled scenario`);
  for (const c of a.choices) {
    if (!off.has(c.mechanism ?? "")) continue;
    if ((c.separate_lines ?? []).some((l) => l.in_headline)) out.push(`${st}: ${c.id} (${c.mechanism}) has a line folded into a headline`);
    if (opts.requireLabels) {
      const phrase = REQUIRED_LABEL_PHRASES[c.mechanism as keyof typeof REQUIRED_LABEL_PHRASES];
      if (!(c.headline_caution ?? "").includes(phrase))
        out.push(`${st}: ${c.id} (${c.mechanism}) lacks its required label (the labels lane's headline_caution must contain "${phrase}")`);
    }
  }
  walk(a, st, out);
  return out;
}
