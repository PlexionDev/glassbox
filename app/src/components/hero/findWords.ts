/** The find list's words for an area's figure (hero/HeroDialogs.tsx FindDialog). */
import type { AreaSet } from "../../../lib/hero.ts";
import { formatCount } from "../../../lib/stats.ts";

/** r6fix (D-557; house member, round 6): said on a district row whose figure is under one home because the state's own law
 * already does what the reform does (New Hampshire's ADU law, credited in the run). The figure itself is unchanged. */
export const ALREADY_LAW_ROW = "Already state law here; adds under 1 home";
/** An area's figure in the find list: its median and range, "not reached", or "no figure". alreadyLaw: the state's law
 * already does what the reform does, so a row under one home says why. */
export function figureWords(areas: AreaSet, id: string, alreadyLaw = false): string {
  const f = areas.figures.get(id);
  if (!f) return "no figure";
  if (f.uncertainReach) return "uncertain reach (a question for counsel)";
  if (!f.q) return "not reached: 0 homes";
  const fig = `median ${formatCount(f.q.p50)}, range ${formatCount(f.q.p10)} to ${formatCount(f.q.p90)}`;
  return alreadyLaw && f.q.p90 < 1 ? `${ALREADY_LAW_ROW} (${fig})` : fig;
}
