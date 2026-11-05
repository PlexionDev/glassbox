/**
 * Private restrictions override check (Part A, E-185; docs/ACCURACY-PARTA-REGISTRATION.md §4; D-297, D-319).
 *
 * What:   For every version of a bill, whether its text overrides private restrictions (HOA, condominium and deed
 *         restrictions) for the permitted use: "override" (o_b = 1) only where a clause voids or overrides private
 *         covenants or association documents without a negation; "carve out" (o_b = 0) where the permission may not
 *         supersede them; "silent" (o_b = 0, labelled judgment, a reading for counsel) where the text says nothing.
 *         A ban on towns requiring a covenant (the str_deed Montana pattern) is not an override.
 * Why:    The eligible-lot stack's step 2 removes R2 = L1 x p_HOA x r_t x (1 - o_b); o_b is read from these findings.
 *         The category is kept apart from the loophole library so its categories, findings and goldens are unchanged.
 * Inputs: clause records ({id, source, source_version, section, text}) from a law snapshot or the committed fixture
 *         fixtures/private_restrictions/pa_bill_clauses.json; data/private_restrictions.json (patterns and wording).
 */

import { readFileSync } from "node:fs";

export const SPEC = JSON.parse(readFileSync(new URL("../data/private_restrictions.json", import.meta.url), "utf8"));
export const PA_BILLS = ["HB 2186", "SB 1346", "HB 2185", "HB 2155", "HB 2109"] as const;

type Clause = { id: string; source: string; source_version: string; section: string; text: string };
export type Reading = "carve_out" | "silent" | "override";
export interface OverrideFinding { bill: string; version: string; category: string; reading: Reading; o_b: 0 | 1; status: "open" | "closed";
  label: string; basis: string; clause: string | null; quote: string | null; wording: string }

// Strikethrough markers and line prefixes of the snapshot text, as the loophole finder normalises them.
const norm = (s: string) => s.replace(/^p\d+ l\d+: /gm, "").replace(/<--/g, " ").replace(/(\w)- (?=[a-z])/g, "$1-").replace(/\s+/g, " ").trim();

function quoteOf(text: string, rx: RegExp): string {
  const m = rx.exec(text);
  return m ? m[0].slice(0, 160) : "";
}

/** One finding per bill version present in the clauses. */
export function checkBill(bill: string, clauses: Clause[]): OverrideFinding[] {
  const src = `:${bill.replace(" ", "")}`;
  const mine = clauses.filter((c) => c.source.endsWith(src));
  if (!mine.length) throw new Error(`${bill}: no clauses`);
  const pn = (v: string) => Number(v.replace(/\D/g, ""));
  const versions = [...new Set(mine.map((c) => c.source_version))].sort((a, b) => pn(a) - pn(b)); // by printer's number, not lexically
  const carve = new RegExp(SPEC.carve_out_if, "i"), over = new RegExp(SPEC.override_if, "i"), neg = new RegExp(SPEC.negation, "i");
  return versions.map((version) => {
    const cs = mine.filter((c) => c.source_version === version);
    // An override sentence counts only without a negation in the same sentence.
    const sentences = (c: Clause) => norm(c.text).split(/(?<=[.;])\s+/);
    const ov = cs.flatMap((c) => sentences(c).filter((s) => over.test(s) && !neg.test(s)).map((s) => ({ c, s })))[0];
    // A carve-out on the housing permission itself is preferred over one on another use in the same section (SB 1346
    // § 603(l) carves out home-based businesses, § 603(m) accessory dwelling units).
    const carves = cs.flatMap((c) => sentences(c).filter((s) => carve.test(s)).map((s) => ({ c, t: s })));
    const cv = carves.find((x) => /dwelling|housing/i.test(x.t)) ?? carves[0];
    const reading: Reading = ov ? "override" : cv ? "carve_out" : "silent";
    const r = SPEC.readings[reading];
    const hit = ov ? { id: ov.c.id, q: quoteOf(ov.s, over) } : cv ? { id: cv.c.id, q: quoteOf(cv.t, carve) } : null;
    return { bill, version, category: SPEC.id, reading, o_b: r.o_b, status: r.o_b === 1 ? "closed" : "open", label: r.label, basis: r.basis,
      clause: hit?.id ?? null, quote: hit?.q ?? null, wording: SPEC.wording[reading] };
  });
}

/** Every Pennsylvania bill Part A checks, every version. */
export function checkPaBills(clauses: Clause[]): OverrideFinding[] {
  return PA_BILLS.flatMap((b) => checkBill(b, clauses));
}

/** o_b for a bill: the latest version's reading (versions sort by printer's number). */
export function oB(findings: OverrideFinding[], bill: string): 0 | 1 {
  const f = findings.filter((x) => x.bill === bill).sort((a, b) => Number(a.version.replace(/\D/g, "")) - Number(b.version.replace(/\D/g, ""))).at(-1);
  if (!f) throw new Error(`${bill}: no private_restrictions_override finding`);
  return f.o_b;
}
