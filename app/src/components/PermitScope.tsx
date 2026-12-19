import type { AnswersFile, Choice } from "../../lib/answers.ts";

/** Explain the published measure at the point of use. Never impute a new-construction subtotal. */
export function PermitScope({ answers, choice }: { answers: AnswersFile; choice: Choice }) {
  if (choice.scenario !== "adu_all_types"
    || !answers.outcome?.includes("conversions and junior ADUs")) return null;
  return <p className="permit-scope">This estimate includes garage and interior conversions and junior ADUs. Census counts of new construction exclude them.</p>;
}
