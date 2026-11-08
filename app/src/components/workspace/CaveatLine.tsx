/**
 * One short caveat line beside a figure, with every required caveat one click away (Phase I caveat cleanup).
 *
 * What: shows lib/results.ts caveatSet()'s short line and a "More" control (a native details element: keyboard and
 *       screen-reader operable, no script) that opens the full caveats, each read as stored in the answer bundle.
 *       Replaces the stack of caveat boxes that sat under the answer sentence and under the map.
 * Inputs: the caveat set (null shows nothing) and a name for the place it sits (data attribute for the checks).
 */
import type { CaveatSet } from "../../../lib/results.ts";

export function CaveatLine({ set, where }: { set: CaveatSet | null; where: string }) {
  if (!set) return null;
  const only = set.full.length === 1 && set.full[0] === set.short;
  if (only) return <p className="ws-caveat-line" data-caveats={where}>{set.short}</p>;
  return (
    <details className="ws-caveat-line ws-caveats" data-caveats={where}>
      <summary><span className="ws-caveat-short">{set.short}</span> <span className="ws-caveat-more">More</span></summary>
      <div className="ws-caveat-full">
        {set.full.map((n) => <p key={n} className="ws-caveat-item">{n}</p>)}
      </div>
    </details>
  );
}
