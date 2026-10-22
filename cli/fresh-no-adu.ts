/**
 * Fresh-case run without the ADU component (D-275, A3; D-255, D-257, D-261).
 *
 * What:   `--fresh-without-adu` runs an as-of fresh case with the ADU uptake level set to zero: the California ADU
 *         table is not read and the calibration holds zero-permit rows for California's tuning counties, so every
 *         ADU output of the run is zero and is not an estimate. The run records this in its provenance
 *         (`as_of.adu_component`) and the flag enters the reproduce command and the run ID.
 * When:   only a fresh case (validation/retrocasts/fresh_cases.json) run as of its date whose as-of California ADU
 *         table is truncated_current, which D-255 bars from computing a pre-cutoff ADU rate. Anything else refuses.
 * Why:    the scored with-reform total of a city's 2–4 unit buildings is the place baseline plus missing middle (plus
 *         parking where listed) and has no ADU term (--place-components), so leaving the ADU block out changes no
 *         scored number (D-261); without this option such a run stops at the D-255 check.
 * Test:   GLASSBOX_NO_ADU_EQUIVALENCE_TEST=<case id> allows the option for that one tuning (non-fresh) case only, so a
 *         test can show on a case whose outcomes are already open that the scored 2–4 unit total is unchanged; such a
 *         run is stamped as an equivalence test.
 */

export const FLAG = "fresh-without-adu";

export interface NoAduInput {
  flag: boolean;
  asOf: boolean;
  caseId?: string;
  freshIds: string[];
  aduTableStatus?: string;
  equivalenceTest?: string;
}

export interface NoAduDecision {
  on: boolean;
  equivalenceTest: boolean;
}

/** Whether the run omits the ADU component; throws when the option is asked for outside its one allowed use. */
export function freshWithoutAdu(o: NoAduInput): NoAduDecision {
  if (!o.flag) return { on: false, equivalenceTest: false };
  if (!o.asOf || !o.caseId) throw new Error(`--${FLAG}: only for an as-of retrocast run (--as-of with --refit)`);
  if (o.equivalenceTest) {
    if (o.equivalenceTest !== o.caseId || o.freshIds.includes(o.caseId))
      throw new Error(`--${FLAG}: the equivalence test names one tuning case and must be that run's case (never a fresh case)`);
    return { on: true, equivalenceTest: true };
  }
  if (!o.freshIds.includes(o.caseId)) throw new Error(`--${FLAG}: ${o.caseId} is not a fresh case (D-275)`);
  if (o.aduTableStatus !== "truncated_current")
    throw new Error(`--${FLAG}: ${o.caseId}'s as-of California ADU table is '${o.aduTableStatus ?? "missing"}'; the option applies only to a truncated_current table (D-255, D-275)`);
  return { on: true, equivalenceTest: false };
}

/** The provenance stamp written to the run's as_of block. */
export function noAduStamp(d: NoAduDecision): Record<string, unknown> {
  return {
    status: "omitted",
    flag: `--${FLAG}`,
    decision: "D-275 (A3); D-255, D-257, D-261",
    what: "ADU uptake level set to zero; the California ADU table was not read; every ADU output of this run is zero and is not an estimate. The scored 2–4 unit with-reform total has no ADU term.",
    ...(d.equivalenceTest ? { equivalence_test: "tuning case run only to test that the scored 2–4 unit total is unchanged; not a published or scored run" } : {}),
  };
}
