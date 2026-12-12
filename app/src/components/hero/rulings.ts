/**
 * Paul's rulings of 2026-12-10 (after the judging panel), as the map page applies them.
 *
 * 1. Missing middle, the fee response, parking and transit leave the headline: they are scenarios, never ranked, and
 *    carry a plain label before the number. 2. The ADU bills lead, with a "likely high" label. 4. Transit is never the
 *    largest effect. 5. A bill that died is said to have died, from the bill-status data, never from fixed text.
 *
 * The labels themselves are the labels lane's (lib/resultLabels.ts, components/ResultLabel.tsx, carried on the hero
 * answer as label and headline); this file only orders the menu and words the died line.
 */
import type { Choice } from "../../../lib/answers.ts";
import { headlineEligible } from "../../../lib/resultLabels.ts";

/** The choices in menu order: the ADU bills first (they lead), then every other bill and reform, which are scenarios
 *  or, for headline-eligible ones, follow the ADU bills (the labels lane's headlineEligible decides). */
export function leadFirst<C extends Pick<Choice, "mechanism" | "kind">>(cs: C[]): { lead: C[]; scenarios: C[] } {
  const lead = cs.filter((c) => c.kind === "bill" && c.mechanism === "adu" && headlineEligible(c as Parameters<typeof headlineEligible>[0]));
  return { lead, scenarios: cs.filter((c) => !lead.includes(c)) };
}

/** "HB 2186" -> "hb2186", the choice id form. */
const billId = (name: string) => name.toLowerCase().replace(/[^a-z0-9]/g, "");

/**
 * The died line for a bill, from the data, never fixed text: the documents lane's outcome in bundles/<st>/bills.json
 * (bill_status.<bill>.outcome, "died at the end of the 2025 to 2026 session; analyzed as a proposal"), shown as a
 * sentence; or, where bills.json has none, a died or session_ended flag in bill_watch.json. Null when neither says so.
 */
export function diedLine(bills: unknown, watch: unknown, state: string, bill: string): string | null {
  const st = (bills as { bill_status?: Record<string, { bill?: string; outcome?: string | null }> } | null)?.bill_status;
  const row = st ? Object.entries(st).find(([k, v]) => billId(v?.bill ?? k) === bill)?.[1] : undefined;
  const outcome = row?.outcome?.trim();
  if (outcome && /\bdied\b/i.test(outcome)) return `${outcome[0]!.toUpperCase()}${outcome.slice(1).replace(/\.?$/, ".")}`;
  return watchDied(watch, state, bill);
}

type Encoded = { bill: string; status?: string | null; died?: boolean; session_ended?: boolean };

/** bill_watch.json: a died or session_ended flag on the bill or its state, or a status naming it. */
function watchDied(watch: unknown, state: string, bill: string): string | null {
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
