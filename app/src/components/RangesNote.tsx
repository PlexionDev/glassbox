/** D-336, D-341: the label every range carries (county ranges D-336, state ranges freeze-3) and the note that county
 *  ranges no longer add up to the state range. The text comes from the bundle (answers.json `ranges`, districts manifest
 *  `ranges`), never typed here. */
export function RangesNote({ ranges }: { ranges?: { label: string; sum_note?: string } }) {
  if (!ranges) return null;
  return <p className="text-small ranges-note">{ranges.label}{ranges.sum_note ? <> {ranges.sum_note}</> : null}</p>;
}
