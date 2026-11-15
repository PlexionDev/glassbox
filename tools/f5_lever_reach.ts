/**
 * The reach a stored lever run makes, rebuilt with the model's own code (D-414), for pipeline/funnel_levers.py's checks.
 *
 * What:   For each job (a stored run's reach settings, read from its run file by the caller), calls
 *         model/src/exclusions.ts as cli/run.ts calls it, on the same frozen inputs: reachExclusions for a population
 *         threshold (the county parts left out), and optOutExclusions with the run's seeded selection stream
 *         (makeRng(streamSeed(seed, stream)), seed from assumptions/baseline.yaml, the tracker's restrictive towns) for an
 *         opt-out (the municipalities that opt out, in order, and the share of reached single-family homes they hold).
 *         The caller compares the result with what the run records. Reading only.
 * Input:  stdin JSON [{ run, reach?: "statewide" | "hb2185" | "<min population>", exclude?: string[] (7-digit places),
 *         opt?: { share, floor, weight, stream } }]. Output: stdout JSON { <run>: { reach_excluded, opt_out, share_taken } }.
 * Run:    node tools/f5_lever_reach.ts < jobs.json
 */
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { municipality, optOutExclusions, reachExclusions, restrictiveTowns, type CountyHomes, type MunicipalPart, type ReachSetting } from "../model/src/exclusions.ts";
import { streamSeed } from "../model/src/params.ts";
import { makeRng } from "../model/src/rng.ts";

const rows = (path: string) => {
  const [head, ...lines] = readFileSync(path, "utf8").trim().split("\n");
  const cols = head!.split(",");
  return lines.map((l) => { const x = l.split(","); return Object.fromEntries(cols.map((c, i) => [c, x[i]!])) as Record<string, string>; });
};
const parts: MunicipalPart[] = rows("data/frozen/census_cousub_reach/cousub_reach_pa.csv").filter((r) => r.geoid!.startsWith("42"))
  .map((r) => ({ geoid: r.geoid!, pop2020: +r.pop_2020!, landSqM: +r.aland_m2!, sfDetached: +r.sf_detached!, housingUnits: +r.homes_all! }));
const counties: CountyHomes = new Map(rows("data/frozen/census_cousub_reach/cousub_reach_county_pa.csv").map((r) => [r.county!, { sfDetached: +r.sf_detached!, housingUnits: +r.homes_all! }]));
const seed = (parse(readFileSync("assumptions/baseline.yaml", "utf8")) as { parameters: { id: string; value: number }[] }).parameters.find((p) => p.id === "seed")!.value;
const tracker = JSON.parse(readFileSync("assumptions/local_implementation/42.json", "utf8")) as { municipalities: { geoid: string; adu: { status: string } }[] };
const restrictive = restrictiveTowns(tracker.municipalities);

interface Job { run: string; reach?: string; exclude?: string[]; opt?: { share: number; floor: number; weight: number; stream: string } }
const jobs = JSON.parse(readFileSync(0, "utf8")) as Job[];
const out: Record<string, unknown> = {};
for (const j of jobs) {
  const x = j.reach;
  const setting: ReachSetting = !x || x === "statewide" || x === "hb2185" ? "statewide" : { minPopulation: Number(x) };
  const reachRows = reachExclusions(parts, counties, setting, j.exclude ?? []);
  let opt: { municipalities: string[]; share: number } | null = null;
  if (j.opt) {
    const already = [...(j.exclude ?? []), ...new Set(reachRows.map((e) => municipality(e.place)))];
    const r = optOutExclusions(parts, counties, { share: j.opt.share, floor: j.opt.floor, restrictiveWeight: j.opt.weight, restrictive }, makeRng(streamSeed(seed, j.opt.stream)), already,
      x === "hb2185" ? { hb2185Homes: 2, districtShare: 0 } : "statewide");
    opt = { municipalities: r.municipalities, share: r.reachedSfDetached > 0 ? Number((r.optedOutSfDetached / r.reachedSfDetached).toFixed(4)) : 0 };
  }
  out[j.run] = { reach_excluded: reachRows.map((r) => r.place), opt_out: opt?.municipalities ?? null, share_taken: opt?.share ?? null };
}
console.log(JSON.stringify(out));
