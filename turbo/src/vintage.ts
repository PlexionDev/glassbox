/**
 * Vintage labels for the developer-choice layer (P1 fix 6, D-245; docs/MODEL-V2-SPEC.md §P4). Not read by production.
 *
 * What:   Whether one origin of the layer used only inputs published by that origin's information date. Inputs that
 *         come from the origin's own tables (ACS release, permits, Treasury) are dated by those tables; the inputs listed
 *         in turbo/assumptions/layer_input_vintages.json (owner rate, FHFA land, T1 premiums, pooled fees, builder split)
 *         carry their own publication dates. An origin is "strict" only if every listed input was published by its
 *         information date; otherwise its layer results are a "revised-history diagnostic".
 * Rule:   information date of a back-test origin o = (o + 1)-06-30; of a retrocast arm = its as-of date.
 */

export interface LayerInput { id: string; published: string; evidence: string; url: string; archive: string }
export type VintageLabel = "strict" | "revised-history diagnostic";

/** The information date of a back-test origin (its annual county permits are released about May of the next year). */
export function originInfoDate(origin: number): string {
  if (!Number.isInteger(origin)) throw new Error(`origin must be a year (got ${origin})`);
  return `${origin + 1}-06-30`;
}

/** The label of one origin, and the inputs published after its information date (ISO dates compare as strings). */
export function layerVintage(infoDate: string, inputs: readonly LayerInput[]): { label: VintageLabel; late: { id: string; published: string }[] } {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(infoDate)) throw new Error(`information date must be YYYY-MM-DD (got ${infoDate})`);
  for (const x of inputs) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(x.published) || !x.evidence || !x.url || !x.archive) throw new Error(`${x.id}: no publication evidence (date, evidence, URL and archive are required)`);
  }
  const late = inputs.filter((x) => x.published > infoDate).map((x) => ({ id: x.id, published: x.published }));
  return { label: late.length ? "revised-history diagnostic" : "strict", late };
}
