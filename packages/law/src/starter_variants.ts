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
 *         missing-middle bill at 2, 3 and 4 homes per building, with and without its no-parking-minimums provision, plus
 *         the four-home draft with HB 2185's section 602(d) tiers (D-428). Each names the stored run it is shown with
 *         (paired_run) and its threshold check reads that run's reach. bill_status: each tracked bill's printer's number
 *         and last recorded action, from the snapshot's bill records (D-428).
 * Why:    the static app cannot run this package in the browser, and the model side may not import it (the two
 *         interface rule, tests/contract.test.ts). The app reads this document as data, like a run bundle.
 * Output: `node packages/law/src/cli.ts starter-variants --out <file>` (the app's copy is
 *         app/public/bundles/pa/bills.json); `--check <file>` fails if that file differs from a rebuild.
 */

import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { FLOOR_CAVEAT, FLOOR_ID } from "./floor.ts";
import { toModelCommand } from "./contract.ts";
import { thresholdCheck, type Kind, type Snap, type StarterBill } from "./starter.ts";

/** D-428: the stored full run each draft is shown with (the dashboard's lever-run id) and that run's reach setting
 *  (--reach-population; null = every municipality). The draft's threshold check is read against it, so text and run must
 *  agree. HB 2185's official run applies section 602(d)'s tiers; the statewide run at four homes is a what-if. */
export interface PairedRun { id: string; reach: "hb2185" | null; what_if: boolean }
export interface VariantSpec { id: string; kind: Kind; settings: Record<string, number | boolean>; run: PairedRun }
export const VARIANTS: VariantSpec[] = [
  { id: "adu_default", kind: "adu", settings: {}, run: { id: "official_sb1346", reach: null, what_if: false } },
  ...[2, 3, 4].flatMap((u): VariantSpec[] => [
    { id: `mm_u${u}_no_parking_minimums`, kind: "missing_middle", settings: { max_units: u, include_no_parking_minimums: true },
      run: u === 4 ? { id: "f5_reach_statewide_hb2185", reach: null, what_if: true } : { id: `mm_u${u}_market`, reach: null, what_if: false } },
    { id: `mm_u${u}_parking_minimums_kept`, kind: "missing_middle", settings: { max_units: u, include_no_parking_minimums: false },
      run: { id: `mm_u${u}_required`, reach: null, what_if: false } },
  ]),
  // D-428: HB 2185's own reading, with section 602(d)'s tiers, for the official run
  { id: "mm_u4_no_parking_minimums_tiers", kind: "missing_middle", settings: { max_units: 4, include_no_parking_minimums: true, include_population_thresholds: true },
    run: { id: "official_hb2185", reach: "hb2185", what_if: false } },
];
const THRESHOLD_CHECK = "population and density thresholds match the run";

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
    const built = build(v.kind, v.settings, snaps);
    const bill = built.bill;
    // D-428: the threshold check reads the reach of the stored run the draft is shown with, not only the draft's own
    const checks = built.checks.map((c) => (c.check === THRESHOLD_CHECK ? thresholdCheck(bill, v.run.reach) : c));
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
      paired_run: v.run,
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
    bill_status: billStatus(snaps[0]),
  };
}

/** D-428: each tracked bill's printer's number and last recorded action, as the snapshot's bill records hold them, for the
 *  briefing memo's status line; as_of is the snapshot's date. */
export const TRACKED = ["HB 2185", "HB 2186", "SB 1346"];
/** Tracked bills the snapshot holds no record for (HB 2155, the parking-minimums bill): their status comes from the committed
 *  bill definition (bills/definitions/<bill>.json, the official record read by the bill watch). */
export const FROM_DEFINITION = ["HB 2155"];
type BillStatus = { bill: string; version: string; last_action: string; outcome?: string; as_of: string };
const REPO = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
/** Paul's ruling of 2026-12-10: a bill that died is said so in the record's exact words. The outcome is copied from the
 *  committed bill definition (bills/definitions/<bill>.json status.outcome, read from the official record by the bill
 *  watch); the version, last action and date stay the snapshot's. */
type Definition = { printers_number?: string | number; status?: { as_of?: string; last_action?: string; outcome?: string } };
function definition(number: string): Definition | undefined {
  const f = join(REPO, "bills", "definitions", `${number.replace(/\s+/g, "").toLowerCase()}.json`);
  return existsSync(f) ? (JSON.parse(readFileSync(f, "utf8")) as Definition) : undefined;
}
export function billOutcome(number: string): string | undefined {
  const o = definition(number)?.status?.outcome;
  return typeof o === "string" && o ? o : undefined;
}
export function billStatus(snap: Snap | undefined): Record<string, BillStatus> {
  const out: Record<string, BillStatus> = {};
  for (const r of (snap?.records["bill"] ?? []) as { number: string; status_history?: { version: string; action: string }[] }[]) {
    const last = r.status_history?.at(-1);
    const outcome = billOutcome(r.number);
    if (TRACKED.includes(r.number) && last) out[r.number] = { bill: r.number, version: last.version, last_action: last.action, ...(outcome ? { outcome } : {}), as_of: snap!.snapshot_date };
  }
  for (const number of FROM_DEFINITION) {
    const d = definition(number);
    if (out[number] || !d?.status?.last_action || !d.status.as_of || d.printers_number === undefined) continue;
    const outcome = billOutcome(number);
    out[number] = { bill: number, version: `PN ${d.printers_number}`, last_action: d.status.last_action, ...(outcome ? { outcome } : {}), as_of: d.status.as_of };
  }
  return out;
}
