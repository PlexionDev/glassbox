/** D-336, D-341: the label a labelled range layer carries beside every range, and its note that county
 *  ranges no longer add up to the state range. The text comes from the bundle (answers.json `ranges`, districts manifest
 *  `ranges`), never typed here. */
import { plainCodes } from "../../lib/plain.ts";
export function RangesNote({ ranges }: { ranges?: { label: string; sum_note?: string } }) {
  if (!ranges) return null;
  return <p className="text-small ranges-note">{plainCodes(ranges.label)}{ranges.sum_note ? <> {plainCodes(ranges.sum_note)}</> : null}</p>;
}
