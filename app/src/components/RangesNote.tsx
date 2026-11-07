/** D-336: the label every range carries (the range layer of the run behind it), and the freeze-3 comparison where one is
 *  given. The label text comes from the bundle (answers.json `ranges`, districts manifest `ranges`), never typed here. */
import { formatCount } from "../../lib/stats.ts";

export function RangesNote({ ranges }: { ranges?: { label: string; freeze3_baseline_five_year?: { p10: number; p50: number; p90: number } | null } }) {
  if (!ranges) return null;
  const f3 = ranges.freeze3_baseline_five_year;
  return (
    <p className="text-small ranges-note">
      {ranges.label}
      {f3 && <> For comparison, the freeze-3 ranges (not the published ones): current law {formatCount(f3.p10)} to {formatCount(f3.p90)}, median {formatCount(f3.p50)} (the median is the same).</>}
    </p>
  );
}
