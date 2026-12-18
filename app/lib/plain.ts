/**
 * Plain words on screen, codes in the sources view (Phase F staffer readability).
 *
 * What: plainCodes() turns a sentence written for the record (decision and experiment numbers such as D-287 or E-181,
 *       the Rules Gate's R14, "freeze-3", "L0 to L8", "Part A") into plain words for the screen; codesIn() lists the
 *       codes a sentence used, and RECORD_NAMES names the record each points to, so the sources view shows that name. Nothing about a
 *       number changes: digits that are figures are left alone (a code is a letter, a hyphen and two or three digits).
 *       En and em dashes become "to" between figures and a comma elsewhere (lib/workspace.ts plainText).
 * Inputs/outputs: strings; no I/O.
 */
import { plainText } from "./workspace.ts";

/**
 * Internal planning references (D-432): the win plan's item numbers (N4, W8a, K12), its work phases ("Phase B"), and
 * lane or branch names (f5/polish). None of them means anything to a reader; the screen never shows them.
 */
export const PLANNING = /\bwin plan\b|\b[NWK]\d{1,2}[a-z]?\b|\bPhase [A-Z]\b|\bf\d\/[a-z][\w-]*|\bpermit-f\d\w*/;
const PLANNING_G = new RegExp(PLANNING.source, "g");

/** stripPlanning on every string of a bundle (the builders call it before they write; identifiers carry no planning reference). */
export function stripPlanningDeep<T>(x: T): T {
  if (typeof x === "string") return stripPlanning(x) as T;
  if (Array.isArray(x)) return x.map(stripPlanningDeep) as T;
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, stripPlanningDeep(v)])) as T;
  return x;
}

/** Plain words in place of the planning references, then the references themselves removed. Nothing else changes. */
export function stripPlanning(s: string): string {
  if (!PLANNING.test(s)) return s;
  let t = s
    .replace(/\bno study in K12, or found in the W1 search, estimates\b/g, "no study we reviewed estimates")
    .replace(/\bno study in K12 estimates\b/g, "no study we reviewed estimates")
    .replace(/\blocally in K12\b/g, "locally in the studies reviewed")
    .replace(/\bwin plan\s+[NWK]\d{1,2}[a-z]?(?:\s+shown)?(?:\s*[,;]\s*[NWK]\d{1,2}[a-z]?(?:\s+shown)?)*/g, "")
    .replace(/\bon the Phase [A-Z] live path\b/g, "on the live path")
    .replace(/\s*\(Phase [A-Z]\)/g, "")
    .replace(/[,;]?\s*\bPhase [A-Z]\b/g, "")
    .replace(/\s*\(\s*[NWK]\d{1,2}[a-z]?(?:\s*[,;]\s*[NWK]\d{1,2}[a-z]?)*\s*\)/g, "")
    .replace(PLANNING_G, "");
  for (let i = 0; i < 2; i++) {
    t = t.replace(/\(\s*[,;:]*\s*\)/g, "").replace(/\(\s*[,;]\s*/g, "(").replace(/\s*[,;]\s*\)/g, ")")
      .replace(/\s+([,;:.])/g, "$1").replace(/ {2,}/g, " ");
  }
  return t.trim();
}

const CODE = /\b(?:[DE]-\d{2,3}[a-z]?|R1[0-9])\b/g;
/**
 * D-433: each decision, experiment or test code a sources view meets, as the plain name of the record it points to
 * (written from that record's row in docs/DECISIONS.md or validation/experiments.json, rendered as docs/EXPERIMENTS.md;
 * tests/app/no-codes-on-screen.test.ts checks that every code the shipped bundles and screens carry has a name here and
 * that its record exists). The bundles keep the codes verbatim; the screen shows these names instead.
 */
type RecordKind = "decision record" | "experiment record" | "test record" | "rule";
const DEC = "docs/DECISIONS.md", EXP = "docs/EXPERIMENTS.md";
const d = (name: string) => ({ kind: "decision record" as RecordKind, name, file: DEC });
const e = (name: string) => ({ kind: "experiment record" as RecordKind, name, file: EXP });
const t = (name: string, file = EXP) => ({ kind: "test record" as RecordKind, name, file });
export const RECORD_NAMES: Record<string, { kind: RecordKind; name: string; file: string }> = {
  "D-006": d("Node's built-in test runner and npm licences read from the lock file"),
  "D-042": d("eligible single-family lot counts"),
  "D-043": d("eligible-lot count, first version scope"),
  "D-045": d("missing middle counts only lots zoned for single-family homes alone"),
  "D-048": d("demand layer: the share of new homes the market absorbs"),
  "D-053": d("transit-oriented density, second version"),
  "D-055": d("hazard costs and insurance in every pro forma"),
  "D-057": d("cross-validation for every imputed estimate"),
  "D-060": d("conventions economists trust"),
  "D-061": d("value gap, binding constraint and rehab lens"),
  "D-076": d("ADU types: the detached benchmark and an all-types variant"),
  "D-081": d("state legislative districts for every state"),
  "D-082": d("ADU uptake final test set redefined"),
  "D-083": d("rule for scoring blind tests"),
  "D-084": d("the inconclusive rule for effect estimates"),
  "D-087": d("county-years kept back for later tests dropped from every baseline fit"),
  "D-092": d("Pennsylvania bills encoded clause by clause"),
  "D-093": d("bill inputs: municipal exclusions and market parking"),
  "D-099": d("Portland retrocast, scored once"),
  "D-102": d("sealing filter for the Portland and Austin cases"),
  "D-107": d("city permit-level truth"),
  "D-109": d("local implementation tracker"),
  "D-115": d("literature benchmark forecasts"),
  "D-116": d("permit shot clocks lever"),
  "D-117": d("rent and home-value block"),
  "D-118": d("light sealing review of the shot-clock paper"),
  "D-121": d("permit-clock lever rulings"),
  "D-123": d("manufactured and modular housing lever"),
  "D-124": d("manufactured placements check"),
  "D-126": d("single-stair lever: the cost channel only"),
  "D-128": d("office conversion sources amended"),
  "D-142": d("baseline bias diagnosis"),
  "D-150": d("baseline centring correction"),
  "D-151": d("seal guard extended to every aggregate"),
  "D-157": d("the no-inspection rule (since lifted)"),
  "D-162": d("mortgage rate lock-in, not tested"),
  "D-168": d("cycle-signal series stopped before the freeze"),
  "D-169": d("the economy choice (typical, expansion, downturn)"),
  "D-173": d("the downturn stress path for ADU, missing-middle and transit-area effects"),
  "D-174": d("rules for odds and the grades behind the result lines"),
  "D-175": d("HB 2186 run with every ADU type it allows"),
  "D-176": d("county property-tax rates and insurance brought to 2024"),
  "D-177": d("state cycle forecast on a longer back-test, rejected"),
  "D-181": d("monthly permits as a state drift, rejected"),
  "D-186": d("the separate legal package"),
  "D-190": d("bandwidth protection"),
  "D-193": d("market sentiment data"),
  "D-198": d("law package coverage tiers"),
  "D-199": d("keeping the law corpus current"),
  "D-205": d("homes added by House and Senate district"),
  "D-215": d("long-history state signals"),
  "D-217": d("BLS documented data products only"),
  "D-218": d("LAUS and PPI frozen at their vintages"),
  "D-223": d("missing-middle caution beside the headline"),
  "D-228": d("fixes before the freeze, including the held alternative estimate"),
  "D-229": d("fixes before the model freeze"),
  "D-232": d("Spokane figures kept back until scored"),
  "D-237": d("the Five Lenses"),
  "D-241": d("transit data, blank outputs and district range uncertainty"),
  "D-243": d("validation protocol, second version"),
  "D-245": d("model bug fixes and vintage audit"),
  "D-246": d("market balance measure"),
  "D-247": d("transit provenance fix"),
  "D-248": d("dated rules register"),
  "D-249": d("dated rules register follow-ups"),
  "D-250": d("Freddie Mac stated in our own words, never fetched"),
  "D-251": d("missing-middle cost scaling limit"),
  "D-252": d("ADU rate base disclosed"),
  "D-254": d("sensitivity cache key fix"),
  "D-255": d("fresh-case overlays"),
  "D-256": d("mortgage spread re-derived"),
  "D-257": d("fresh cases without the ADU component"),
  "D-258": d("nothing made public without a written request"),
  "D-261": d("Raleigh scored without the ADU component"),
  "D-265": d("Raleigh ordinance reading"),
  "D-266": d("remaining known limits classified"),
  "D-268": d("current-law bridge for laws still rolling out"),
  "D-269": d("district split by where homes were built, registered"),
  "D-270": d("third model freeze preparation"),
  "D-271": d("display fixes before the freeze, including odds only for back-tested results"),
  "D-272": d("transit feed provider terms"),
  "D-273": d("pre-freeze disclosures"),
  "D-275": d("third model freeze rulings"),
  "D-276": d("starter-bill floor clause"),
  "D-277": d("fresh-case comparison-city rules"),
  "D-278": d("transit feed keep rule"),
  "D-279": d("Pennsylvania transit feeds"),
  "D-281": d("blind tests scored once"),
  "D-284": d("no-inspection rule lifted"),
  "D-285": d("approved calibration card"),
  "D-287": d("missing-middle Census-basis sensitivity note"),
  "D-288": d("shared-lot rules for combined results"),
  "D-291": d("knowledge-base plans"),
  "D-292": d("approved shared-lot accounting"),
  "D-296": d("frozen BLS price snapshot"),
  "D-299": d("York and WPRDC terms"),
  "D-302": d("truth rows whose terms did not clear"),
  "D-318": d("yearly figures from the simulated futures"),
  "D-319": d("the next-version eligible-lot stack"),
  "D-320": d("workspace yearly figures and next-version funnel"),
  "D-323": d("fourth model freeze candidate registered"),
  "D-325": d("fourth model freeze registration, first amendment"),
  "D-327": d("fourth model freeze registration, second amendment"),
  "D-331": d("gate dry run"),
  "D-332": d("fourth model freeze scored once: not adopted"),
  "D-333": d("fourth model freeze scoring restarted after an aborted start"),
  "D-334": d("three rulings: inputs whose terms never cleared dropped, the eligible-lot stack test deferred, the AI plan recorded"),
  "D-335": d("fourth model freeze second start aborted"),
  "D-336": d("range layer adopted for ranges only"),
  "D-337": d("2026 permits check registered"),
  "D-339": d("2026 permits check: earlier exposure accepted"),
  "D-340": d("terms hunt"),
  "D-341": d("range layer narrowed to county ranges"),
  "D-342": d("terms-hunt rulings"),
  "D-345": d("county ranges back on one range model"),
  "D-346": d("missing-middle uptake refit run on development data"),
  "D-347": d("missing-middle uptake refit stopped"),
  "D-348": d("accuracy experiments frozen"),
  "D-349": d("map and scoping"),
  "D-350": d("levers and results"),
  "D-352": d("district report and other generated documents"),
  "D-353": d("Indiana, Kansas and Oklahoma added"),
  "D-354": d("fiscal effects by level of government (data and calculation)"),
  "D-355": d("fiscal method fixes after the first public-finance review"),
  "D-356": d("fiscal method fixes after the second public-finance review"),
  "D-357": d("the public budgets panel and output sections"),
  "D-359": d("the If the market turns panel (economies side by side, market conditions now)"),
  "D-360": d("display text beside answers, ranges and reach"),
  "D-361": d("charts and generated documents"),
  "D-362": d("accuracy record and reproducibility records"),
  "D-363": d("parcel-truth copies"),
  "D-364": d("accuracy panel fixes"),
  "D-366": d("no en or em dashes on screen"),
  "D-367": d("combined pending bills"),
  "D-369": d("combined-bills finding in the Policy Scenario Comparison"),
  "D-371": d("release checks for generated documents"),
  "D-372": d("pending bills for Indiana and Kansas"),
  "D-373": d("lever evidence register"),
  "D-375": d("Kansas HB 2088 added to current law"),
  "D-380": d("Pennsylvania lot-size cap what-ifs"),
  "D-383": d("parking per home lever"),
  "D-385": d("by-right approval and design standards levers"),
  "D-387": d("levers wired into the model and the app"),
  "D-388": d("local opt-out lever"),
  "D-389": d("funnel plan"),
  "D-391": d("homes the bill allows and homes that fit, by area"),
  "D-392": d("the funnel display"),
  "D-395": d("funnel data in the build"),
  "D-396": d("lever review fixes"),
  "D-397": d("the Five Lenses for every area"),
  "D-398": d("lot-room check on fresh Minnesota counties, scored once: passed"),
  "D-399": d("Pencils rebuild, not scored"),
  "D-400": d("lever review"),
  "D-401": d("county permit office rows in the Pencils measure"),
  "D-402": d("public budgets by House and Senate district"),
  "D-403": d("New Hampshire observed Pencils"),
  "D-404": d("New Hampshire public budget inputs"),
  "D-405": d("current model version regeneration, model side"),
  "D-406": d("fifth model freeze regeneration"),
  "D-407": d("submission documents brought to the fifth model freeze build"),
  "D-410": d("Five Lenses number format"),
  "D-414": d("the Five Lenses at lever settings"),
  "D-416": d("public budgets for Oklahoma and New Hampshire"),
  "D-417": d("public budgets, second round"),
  "D-427": d("test record page"),
  "D-428": d("records brought up to the current model version"),
  "D-429": d("display fixes from the review panel"),
  "D-431": d("held re-tuned missing-middle alternative rerun"),
  "D-432": d("plain words on screen"),
  "D-433": d("national map and plain record names"),
  "D-440": d("ADU bills on attached lots and house size"),
  "D-441": d("ranges widened where back-tests that ran into a bust found them too narrow"),
  "D-450": d("October forecast records rebuilt on model version 6"),
  "D-451": d("October check without the state law ledgers"),
  "D-458": d("bust-year widening left out of model version 6"),
  "D-488": d("the spread of project returns drawn around its fitted value"),
  "D-455": d("older accuracy confirmation labelled a historical record"),
  "D-439": d("state laws already in the current-law path"),
  "D-436": d("site menu and links into the workspace"),
  "D-437": d("the front door: the 3D map intro"),
  "D-442": d("bill watch, your own scenario, your mapped bill and combined stacks"),
  "D-443": d("one readable sources view for every figure"),
  "D-444": d("transit homes by station area, withdrawn statute texts and one measure per assumption panel"),
  "D-446": d("submission documents in plain words, and no internal tags on screen"),
  "D-447": d("rail stations from the transit database facility inventory"),
  "D-453": d("the guided answer back as the home page and the 3D map on its own page"),
  "D-460": d("offline reproduce route, committed figure quantiles and check commands that leave the tree clean; every other state and the District of Columbia on the site, with coverage labels and map files"),
  "D-454": d("the site always light, whatever the system setting"),
  "D-461": d("district figures split by the 2020 census blocks, with the ACS district estimates shown as a cross-check"),
  "D-480": d("what is known about a result in three lines, replacing the confidence label"),
  "D-519": d("3D map shows each area's added homes; one wording for how district figures are made"),
  "D-532": d("The evidence the economists asked for, placed beside the current figures"),
  "D-535": d("a data grade for every state, a check that every listed state shows its full depth, and how ranges held in calm and bust years"),
  "D-537": d("Rounded home counts, the number check page and presenter mode"),
  "D-538": d("What better data would buy, and the forecast log that scores itself"),
  "D-540": d("what a bill means for a town: the constituent page, in English and Spanish"),
  "D-545": d("public budget effects for every working state: revenue and service costs by district"),
  "D-549": d("home counts rounded the same way in the documents as in the tool"),
  "D-550": d("live page checks: every state page loads, and the bill reader shows one figure for one bill"),
  "D-557": d("round 6 fixes: the bill reader lists the sentences it did not read, town pages by state, plain track-record line"),
  "E-043": e("recession stress path"),
  "E-053": e("ADU other-types variant"),
  "E-054": e("detached ADU benchmark refit"),
  "E-055": e("why a city's combined median exceeds its parts"),
  "E-058": e("baseline back-test, corrected"),
  "E-067": e("household growth as of each origin"),
  "E-070": e("builder establishment growth"),
  "E-074": e("missing-middle re-tuned alternative"),
  "E-080": e("permit shot clocks lever"),
  "E-081": e("rent and value reporting block"),
  "E-082": e("permit-duration spread"),
  "E-083": e("SB 1346 permit clock for ADUs"),
  "E-084": e("Kansas deemed-approval clause"),
  "E-086": e("single-stair buildings lever"),
  "E-087": e("manufactured and modular housing lever"),
  "E-088": e("manufactured placements check"),
  "E-091": e("office conversion feasibility"),
  "E-092": e("office conversion measurement"),
  "E-094": e("long-range household growth context"),
  "E-100": e("ADU transfer factor by state and county type"),
  "E-101": e("fees per new home"),
  "E-104": e("land price signal"),
  "E-105": e("baseline bias diagnosis"),
  "E-106": t("California ADU year-to-year term, waiting"),
  "E-108b": e("baseline bias over the housing cycle"),
  "E-120": e("metro-first forecast"),
  "E-121": e("value-to-cost cycle signal"),
  "E-122": e("lagged net migration"),
  "E-123": e("lagged rental vacancy"),
  "E-129": e("mortgage rate lock-in"),
  "E-134": e("economy choice"),
  "E-135": e("downturn stress label"),
  "E-136": e("county property-tax rates and insurance in the pencil test"),
  "E-137": e("state cycle signals on a longer back-test"),
  "E-146": e("job postings signal"),
  "E-150": e("attention signal"),
  "E-155": e("hierarchical transition model"),
  "E-172": e("district range uncertainty, not adopted"),
  "E-177": e("district split, third look"),
  "E-180": e("enacted-law ramp-up"),
  "E-181": e("districts split by where homes were built"),
  "E-182": t("Raleigh, scored once", DEC),
  "E-183": t("Grand Rapids, scored once", DEC),
  "E-184": t("builder economics rebuild check, retired unscored"),
  "E-185": e("eligible-lot stack test (not scored)"),
  "E-186": t("hybrid parcel approach check, waiting"),
  "E-188": t("fourth model freeze, scored once"),
  "E-189": t("2026 county permits check, scored once"),
  "E-191": e("missing-middle uptake refit (stopped)"),
  "E-192": t("lot-room check on fresh Minnesota counties, scored once"),
  "E-193": t("Pencils check, waiting"),
  "E-194": t("Market lens balance against later rent growth, scored once"),
  "E-196": t("Spokane, scored once"),
  "E-197": t("October 2026 permits check, waiting", DEC),
  "E-199": e("ADU bills on attached lots, house size and ADU-types inputs (not a test)"),
  "E-200": t("range widening calibrated on past back-tests, October 2026 check waiting", DEC),
  "E-198": e("state law ledgers in the current-law path (not a test)"),
  "E-202": t("state permit forecasts against Census counts, 2027 to 2031, waiting"),
  R1: { kind: "rule", name: "the Rules Gate's secret scan", file: "RULES-GATE.md" },
  R2: { kind: "rule", name: "the Rules Gate's dependency licence check", file: "RULES-GATE.md" },
  R5: { kind: "rule", name: "the Rules Gate's personal-data check", file: "RULES-GATE.md" },
  R6: { kind: "rule", name: "the Rules Gate's provenance check", file: "RULES-GATE.md" },
  R7: { kind: "rule", name: "the Rules Gate's automated-acquisition check", file: "RULES-GATE.md" },
  R11: { kind: "rule", name: "the Rules Gate's AI-use log check", file: "RULES-GATE.md" },
  R12: { kind: "rule", name: "the Rules Gate's restricted-sources check", file: "RULES-GATE.md" },
  R13: { kind: "rule", name: "the Rules Gate's privacy keyword check", file: "RULES-GATE.md" },
  R14: { kind: "rule", name: "the Rules Gate's number check", file: "RULES-GATE.md" },
  R16: { kind: "rule", name: "the Rules Gate's document length limits", file: "RULES-GATE.md" },
  R18: { kind: "rule", name: "the Rules Gate's no-keys check", file: "RULES-GATE.md" },
  R19: { kind: "rule", name: "the Rules Gate's copy guide", file: "RULES-GATE.md" },
  "D-542": d("every reasonable way to run each headline, and where the published figure sits"),
};

/** "test record: Spokane, scored once (docs/EXPERIMENTS.md)": the record a code points to, with its file. */
export function recordLabel(code: string): string {
  const r = RECORD_NAMES[code];
  if (r) return `${r.kind}: ${r.name} (${r.file})`;
  return code.startsWith("E-") ? `an experiment record (${EXP})` : code.startsWith("R") ? "a Rules Gate rule (RULES-GATE.md)" : `a decision record (${DEC})`;
}

/** A source line for the screen: each code replaced by its record's plain name; the file paths and everything else unchanged. */
export function namedCodes(s: string): string;
export function namedCodes(s: string | null | undefined): string | undefined;
export function namedCodes(s: string | null | undefined): string | undefined {
  return s == null ? undefined : namedMechanisms(s.replace(CODE, (c) => `[${recordLabel(c)}]`));
}

/**
 * D-446: the six lever mechanisms of docs/POLICY-LEVER-CATALOG.md, which run method notes tag in parentheses ("Channel A (M2)"),
 * named in words on screen. Nothing else in the note changes.
 */
export const MECHANISMS: Record<string, string> = {
  M1: "where you can build", M2: "what it costs", M3: "what it's worth", M4: "how long and how risky", M5: "who builds and how much", M6: "existing stock",
};
const MECH_TAG = /\((M[1-6])\)/g;
export function namedMechanisms(s: string): string {
  return s.replace(MECH_TAG, (_, m: string) => `(the "${MECHANISMS[m]}" mechanism)`);
}

/** D-460 (states lane): a district id that looks like a Rules Gate code (Vermont's Rutland districts: R and a number from ten up)
 *  is an id, not a code. In a bundle's JSON text, the value of a "district" or "id" field, or an object key, that is
 *  exactly such an id is removed before codes are looked for; free text is never exempted. */
export const DISTRICT_ID_FIELDS = /"(?:district|id|district_id)":"(R1[0-9])"|"(R1[0-9])":\{/g;
export function withoutDistrictIds(jsonText: string): string {
  return jsonText.replace(DISTRICT_ID_FIELDS, (m) => m.replace(/R1[0-9]/, "district-id"));
}

export function codesIn(s: string): string[] {
  return [...new Set(s.match(CODE) ?? [])];
}

/**
 * Internal test-handling words in public, plain wording (lane f6/headline, second judging round: "script touched sealed
 * test data" and "held back as a sealed test" read as internal notes on screen). Records keep their own words; this is
 * applied wherever plainCodes is, and tests/app/headline-honesty.test.ts checks no screen text still says "sealed".
 */
export const PUBLIC_WORDS: [RegExp, string][] = [
  // a law's own term (North Carolina S.L. 2023-142: building plans bearing a design professional's seal), not test handling
  [/\bwith sealed plans\b/g, "with plans under a licensed design professional's seal"],
  [/\ba sealed tuning case\b/g, "a tuning case kept back for a later test"],
  [/\bfigures held in the sealed note\b/g, "its figures kept outside the repository until that test is scored"],
  [/\bwith the sealed-case material\b/g, "with the other material kept back for testing"],
  [/\bbefore it was sealed\b/g, "before it was kept back as a test"],
  [/\bsealed test data\b/g, "data kept back for later tests"],
  [/\bsealed county-years\b/g, "county-years kept back for later tests"],
  [/\bsealed\b/g, "kept back for testing"],
  // a law's own term for rules that run until a later act (North Carolina's triplex rules, Vermont's Act 250 exemptions)
  [/\binterim\b/g, "temporary"],
  [/\bInterim\b/g, "Temporary"],
];
export function publicWords(s: string): string {
  for (const [a, b] of PUBLIC_WORDS) s = s.replace(a, b);
  return s;
}

export function plainCodes(s: string): string {
  let t = publicWords(namedMechanisms(stripPlanning(plainText(s))))
    .replace(/\(E-181 location basis\)/g, "(by where homes were built)")
    .replace(/the E-181 location basis/g, "where homes were built")
    // D-429: freeze-3 is an earlier frozen version, not the current one (lib/freeze.ts names the current one)
    .replace(/\bmodel-freeze-3\b/g, "the third model freeze")
    .replace(/\bfreeze-3's\b/g, "the third model freeze's")
    .replace(/\bmodel freeze 3\b/gi, "the third model freeze")
    .replace(/\bfreeze-3\b/g, "the third model freeze")
    .replace(/\bL0 to L8\b/g, "the nine steps")
    .replace(/\bL8\b/g, "the last step")
    .replace(/\bL([0-7])\b/g, "step $1")
    .replace(/\bPart A\b/g, "the eligible-lot study")
    .replace(/\s*\([^()]*\b[\w/.-]+\.(?:json|md|py|ts|yaml)\b[^()]*\)/g, "")
    .replace(/\s*\(PIT [0-9.]+\)/g, "")
    .replace(/\bPIT [0-9.]+\b/g, "")
    .replace(/\bsee\s+(?=(?:[DE]-\d{2,3}|R1\d)\b)/g, "")
    .replace(CODE, "");
  // tidy what the codes leave behind
  for (let i = 0; i < 3; i++) {
    t = t.replace(/\(\s*(?:and|amendment\s*\d*)?\s*[,;:]*\s*\)/g, "")
      .replace(/\(\s*[,;]\s*/g, "(")
      .replace(/\s*[,;]\s*\)/g, ")")
      .replace(/\(\s+/g, "(").replace(/\s+\)/g, ")")
      .replace(/,\s*,/g, ",").replace(/;\s*;/g, ";")
      .replace(/\s+([,;:.])/g, "$1")
      .replace(/[,;:]+(?=\.|$)/g, "")
      .replace(/ {2,}/g, " ").trim();
  }
  return t.replace(/^\s*[:,;]\s*/, "").trim();
}

/** True when a visible sentence still carries an internal code or planning reference (the browser check and tests use it). */
export function hasCode(s: string): boolean {
  return /\b(?:[DE]-\d{2,3}[a-z]?|R1[0-9])\b|\bL[0-8]\b|freeze-3/.test(s) || PLANNING.test(s);
}

/** D-458 (Paul, 2026-12-10, option c): the plain line beside the ranges, on screen and in every brief, that the bust-year
 *  widening is left out of model version 6 (pipeline/briefs.py DOWNTURN_NOTE carries the same words). */
export const DOWNTURN_NOTE = "Downturn ranges are not widened for past bust years: that step used data kept back for later tests of the model.";

/**
 * Why a state's current-law median sits above the stated rule (lane f6/headline, second judging round: Pennsylvania's
 * 138,064 (138,620 before the σ correction) is about a tenth above five times its 2023 to 2025 average and above the sum of its county medians). Said
 * beside the state figure and in the Model and Assumptions Overview. No figure is computed here; the Pennsylvania clause
 * is a rounded statement of the economist's check, which tests/app/headline-honesty.test.ts recomputes from the bundles.
 */
export function stateSumNote(stateAbbr?: string): string {
  return "Why the state figure is above five times the recent average: each county's simulated futures lean upward (permits vary in proportion, so a strong run adds more than a weak run takes away), and the state adds its counties future by future, so the middle of those sums sits above the sum of the county middles"
    + (stateAbbr === "PA" ? " (in Pennsylvania by about a tenth)." : ".");
}

