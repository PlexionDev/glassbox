/**
 * Paul's rulings of 2026-12-10 (after the judging panel), as the map page applies them.
 *
 * 1. Missing middle, the fee response, parking and transit leave the headline: they are scenarios, never ranked, and
 *    carry a plain label before the number. 2. The ADU bills lead, with a "likely high" label. 4. Transit is never the
 *    largest effect. 5. A bill that died is said to have died, from the bill-status data, never from fixed text.
 *
 * The labels lane is writing the shared labels (KnownFacts and its ruling labels). Until they are exported, the
 * wording here is Paul's, quoted where he gave it; replace scenarioLabel with the labels lane's export when it lands.
 * The ADU label states no ratio: the 0.69 figure and its band come only from the committed, published test record,
 * which the labels lane wires.
 */
import type { Choice } from "../../../lib/answers.ts";

/** The mechanisms that lead (headline results). */
export const LEADS = new Set(["adu"]);

/** The plain label shown before a choice's number, or null for none. */
export function scenarioLabel(c: Pick<Choice, "mechanism">): string | null {
  switch (c.mechanism) {
    case "adu": return "Likely high: in the locked test, actual permits came in below the estimate.";
    case "missing_middle": return "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower.";
    case "fees": return "Scenario: this result fails its check against published studies.";
    case "parking":
    case "tod": return "Scenario: there is no past reform to test against; the one direct US study found no effect.";
    default: return null;
  }
}

/** The choices in menu order: ADU bills first (they lead), then the other bills and reforms, which are scenarios. */
export function leadFirst<C extends Pick<Choice, "mechanism" | "kind">>(cs: C[]): { lead: C[]; scenarios: C[] } {
  const lead = cs.filter((c) => c.kind === "bill" && LEADS.has(String(c.mechanism)));
  return { lead, scenarios: cs.filter((c) => !lead.includes(c)) };
}

type Encoded = { bill: string; status?: string | null; died?: boolean; session_ended?: boolean };


/**
 * "died at the end of the 2025 to 2026 session; analyzed as a proposal" when the bill-status data marks the bill as
 * dead (a died or session_ended flag, or a status naming it); null otherwise. The session words come from the data.
 */
export function diedLine(watch: unknown, state: string, bill: string): string | null {
  const s = (watch as { states?: Record<string, { session?: string; session_ended?: boolean; encoded?: Encoded[] }> } | null)?.states?.[state];
  const e = s?.encoded?.find((x) => x.bill === bill);
  if (!s || !e) return null;
  // a bill dies with its session unless the data says it was enacted
  const enacted = /\b(enacted|signed|approved by the governor|act no)\b/i.test(e.status ?? "");
  const dead = e.died === true || e.session_ended === true || (s.session_ended === true && !enacted) || /\b(died|dead|session ended)\b/i.test(e.status ?? "");
  if (!dead) return null;
  const years = /(\d{4})\s*-\s*(\d{4})/.exec(s.session ?? "");
  return `Died at the end of the ${years ? `${years[1]} to ${years[2]} ` : ""}session; analyzed as a proposal.`;
}
