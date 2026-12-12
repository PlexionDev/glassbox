/**
 * "Other ways to estimate this": the missing-middle alternatives in one titled block (lane f6/headline, after the second
 * judging round, where HB 2185 showed 4,904 and then about 1,500, 2,100 and 1,300 in back-to-back paragraphs).
 *
 * What: one figure leads (the model's, with its upper-end label); the held re-tune (alternative_estimate) and the
 *       Census-basis sensitivity (sensitivity_note) move into one block, each saying what it is. Text is the bundle's
 *       own, with record codes removed (plainCodes); no figure is typed or computed here.
 * Used by: the guided answer (AnswerCard), the comparison cards (Compare), the front door (hero) and the workspace.
 */
import type { Choice } from "./answers.ts";
import { plainCodes } from "./plain.ts";

export const OTHER_TITLE = "Other ways to estimate this";
export const OTHER_INTRO = "These are not this result's figure, and neither is adopted. Each sets the missing-middle rate a different way; the figure above stays the model's, read as an upper end.";
export interface OtherEstimate { what: string; text: string }
export interface OtherEstimates { title: string; intro: string; items: OtherEstimate[] }

export function otherEstimates(c: Pick<Choice, "alternative_estimate" | "sensitivity_note"> | null | undefined): OtherEstimates | null {
  if (!c) return null;
  const items: OtherEstimate[] = [];
  if (c.alternative_estimate) items.push({ what: "Re-tuned to measured city outcomes", text: plainCodes(c.alternative_estimate) });
  if (c.sensitivity_note) items.push({ what: "Census-basis uptake rate", text: plainCodes(c.sensitivity_note) });
  return items.length ? { title: OTHER_TITLE, intro: OTHER_INTRO, items } : null;
}
