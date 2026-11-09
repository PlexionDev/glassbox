/**
 * Starter-bill variants document (Phase I of the dashboard, docs/GLASSBOX-DASHBOARD-SPEC.md Section 11 item 5).
 *
 * What:   builds Pennsylvania's starter bills (starterFor, the same call `make law-starter` uses) for every setting the
 *         dashboard's levers can express in bill text, from the package's committed Pennsylvania snapshot extract
 *         (fixtures/pa, the snapshot the golden bills come from), and writes one JSON document: per variant the
 *         starter settings, the bill text (title, header, every section's lead and paragraphs, the floor clause
 *         marked), provenance, the lever-settings provisions, the model command and the section 4e checks (status,
 *         its detail as "note", and whether the check reads only the snapshot's extract of the act). mpc_snapshot lists the
 *         Municipalities Planning Code sections the snapshot holds, so a pass on a scan of the act can be read for
 *         what it covers: those sections, not the whole act.
 *         Variants: the ADU bill at its defaults (an MPC amendment with the 14-day decision deadline) and the
 *         missing-middle bill at 2, 3 and 4 homes per building, with and without its no-parking-minimums provision.
 * Why:    the static app cannot run this package in the browser, and the model side may not import it (the two
 *         interface rule, tests/contract.test.ts). The app reads this document as data, like a run bundle.
 * Output: `node packages/law/src/cli.ts starter-variants --out <file>` (the app's copy is
 *         app/public/bundles/pa/bills.json); `--check <file>` fails if that file differs from a rebuild.
 */

import { FLOOR_CAVEAT, FLOOR_ID } from "./floor.ts";
import { toModelCommand } from "./contract.ts";
import type { Kind, Snap, StarterBill } from "./starter.ts";

export interface VariantSpec { id: string; kind: Kind; settings: Record<string, number | boolean> }
export const VARIANTS: VariantSpec[] = [
  { id: "adu_default", kind: "adu", settings: {} },
  ...[2, 3, 4].flatMap((u): VariantSpec[] => [
    { id: `mm_u${u}_no_parking_minimums`, kind: "missing_middle", settings: { max_units: u, include_no_parking_minimums: true } },
    { id: `mm_u${u}_parking_minimums_kept`, kind: "missing_middle", settings: { max_units: u, include_no_parking_minimums: false } },
  ]),
];

type Build = (kind: Kind, settings: Record<string, number | boolean>, snaps: Snap[]) => { bill: StarterBill; checks: { check: string; status: string; detail?: string }[] };

/** Checks that read the act's text in the snapshot: their result covers the sections the snapshot holds, not the act. */
export const SNAPSHOT_SCANS = new Set([
  "cited sections exist in the snapshot",
  "defined terms defined once and used",
  "terms used are defined (in the bill, the target act or a logged mapping)",
  "act-wide use of newly defined terms",
  "reverse cross-references to the amended sections",
  "added subsections are free in the amended section",
]);
const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];

export function starterVariants(build: Build, snaps: Snap[]): Record<string, unknown> {
  const variants: Record<string, unknown> = {};
  for (const v of VARIANTS) {
    const { bill, checks } = build(v.kind, v.settings, snaps);
    const fails = checks.filter((c) => c.status === "fail");
    if (fails.length) throw new Error(`${v.id}: checks failed: ${fails.map((c) => c.check).join("; ")}`);
    if (!bill.provenance.some((p) => p.provision === FLOOR_ID)) throw new Error(`${v.id}: no floor clause`);
    variants[v.id] = {
      kind: v.kind, settings: bill.settings, name: bill.name, snapshot_date: bill.snapshot_date, law_package_version: bill.law_package_version,
      header: { legal_text: bill.header_footer },
      title: { legal_text: bill.title },
      parts: bill.parts.map((p) => ({ id: p.id, kind: p.kind, label: { legal_text: p.label }, lead: { legal_text: p.lead },
        paras: p.paras.map((x) => ({ legal_text: x.text, provision: x.provision ?? null, floor: x.provision === FLOOR_ID })) })),
      provenance: bill.provenance.map((p) => ({ provision: p.provision, source: p.source, tier: (p as { tier?: string }).tier ?? null })),
      lever_settings: bill.lever_settings.provisions.map((p) => ({ id: p.id, lever: p.lever, mapping: p.mapping, ...(p.bias ? { bias: p.bias } : {}) })),
      model_command: toModelCommand(bill.lever_settings),
      checks: checks.map((c) => ({ check: c.check, status: c.status, note: c.detail ?? null, scope: SNAPSHOT_SCANS.has(c.check) ? "snapshot extract" : null })),
    };
  }
  const mpc = [...new Set((snaps[0]?.records["statute_section"] ?? []).filter((x: { code: string }) => x.code === "MPC").map((x: { section: string }) => String(x.section)))]
    .sort((a, b) => parseFloat(a) - parseFloat(b) || a.localeCompare(b));
  const list = mpc.length > 1 ? `${mpc.slice(0, -1).join(", ")} and ${mpc[mpc.length - 1]}` : mpc.join("");
  return {
    schema_version: "0.1",
    about: "Pennsylvania starter bills from the law package (starterFor on its committed snapshot extract), one per setting the bill templates can write. Written by node packages/law/src/cli.ts starter-variants. Not legal advice: a starting draft for legislative counsel.",
    counsel_caveat: { legal_text: "A starting draft for legislative counsel, not final language. Not legal advice." },
    floor_caveat: { legal_text: FLOOR_CAVEAT },
    mpc_snapshot: {
      sections: mpc, sections_text: list, count: mpc.length,
      note: `The checks that scan the act read the package's snapshot of the Municipalities Planning Code, which holds ${WORDS[mpc.length] ?? "a few"} of its sections (sections ${list}), not the whole act. A pass on those checks means nothing was found in those sections; other sections of the act were not read.`,
    },
    variants,
  };
}
