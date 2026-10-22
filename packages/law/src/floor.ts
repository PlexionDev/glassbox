/**
 * Floor clause of the starter bills (Paul's ruling, 2026-10-22; D-276).
 *
 * What:   addFloorClause() adds one express clause to each starter bill's operative section: the section sets minimum
 *         standards, a local ordinance may be more permissive, and a more restrictive local provision is void to the extent
 *         of the conflict. Pennsylvania: a new lettered subsection of the section the bill adds (MPC § 603.2 or
 *         § 603.3), in that section's own form (a 'Heading.--' lead where its other subsections have one). New
 *         Hampshire: a new numbered paragraph of the amended RSA section (a new part inserting it after the last
 *         paragraph, as the bill's other new paragraphs are inserted, or the next paragraph of the new section).
 * Why:    Every other operative provision is official text of a library clause; no enacted text in the library states
 *         this rule for these sections, so the clause is template wording. It is marked as such in the provenance
 *         table, the header and the reports, with the counsel caveat.
 */

import type { Para, Part, ProvRow } from "./starter.ts";

export const FLOOR_ID = "floor_clause";
export const FLOOR_CLAUSE_ID = "template:floor_clause (D-276)";
export const FLOOR_CAVEAT = "The floor clause (minimum standards; a more permissive local rule allowed; a conflicting local provision void to the extent of the conflict) is template wording added by project decision D-276, not official text of a library clause: whether it displaces conflicting local rules, and how it applies to home rule charters, is a question for legislative counsel.";

/** The clause text in each state's form. */
export function floorText(state: "PA" | "NH", label: string, heading: boolean): string {
  if (state === "PA") return `(${label}) ${heading ? "Minimum standards.--" : ""}The provisions of this section establish minimum standards. A municipality may adopt or apply an ordinance provision that is more permissive than this section. A provision of a municipal ordinance that is more restrictive than this section is void to the extent of the conflict.`;
  return `${label}. The provisions of this section are minimum requirements. A municipality may adopt an ordinance or regulation that is more permissive than this section. Any municipal ordinance or regulation that is more restrictive than this section shall be void to the extent of the conflict.`;
}

const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"];

function provRow(state: string, year: number): ProvRow {
  return { provision: FLOOR_ID, clause: FLOOR_CLAUSE_ID, source: "Glassbox template wording (D-276)", state, year, enacted: false,
    tier: "template wording (project decision D-276); not official text; question for counsel", adaptations: [], fills: [] };
}

/** Pennsylvania: the next subsection of the section the bill adds. */
export function addFloorPA(parts: Part[], prov: ProvRow[], year: number): void {
  const p = [...parts].reverse().find((x) => x.kind === "add");
  if (!p) throw new Error("floor clause: the bill adds no section");
  const subs = p.paras.filter((x) => x.clause && /^\(([a-z])\) /.test(x.text));
  const last = /^\(([a-z])\) /.exec(subs.at(-1)!.text)![1]!;
  const label = String.fromCharCode(last.charCodeAt(0) + 1);
  const heading = subs.every((x) => /^\([a-z]\) [A-Z][^.]{0,60}\.--/.test(x.text));
  p.paras.push({ text: floorText("PA", label, heading), clause: FLOOR_CLAUSE_ID, provision: FLOOR_ID, new: true });
  prov.push(provRow("PA", year));
}

/** New Hampshire: a new paragraph of the new section (missing middle), or a new part inserting the next paragraph of
 *  the amended section after the bill's last inserted one (ADU). Parts after it are renumbered. */
export function addFloorNH(parts: Part[], prov: ProvRow[], year: number, heading: string): void {
  const add = parts.find((x) => x.kind === "add");
  if (add) {
    const nums = add.paras.filter((x) => x.clause).map((x) => /^([IVXL]+)\. /.exec(x.text)?.[1]).filter(Boolean) as string[];
    const next = ROMAN[ROMAN.indexOf(nums.at(-1)!) + 1]!;
    add.paras.push({ text: floorText("NH", next, false), clause: FLOOR_CLAUSE_ID, provision: FLOOR_ID, new: true });
  } else {
    const amend = parts.filter((x) => x.kind === "amend");
    const target = amend.at(-1)!.target;
    const nums = amend.filter((x) => x.target === target).flatMap((x) => x.paras).map((x) => /^([IVXL]+)\. /.exec(x.text)?.[1]).filter(Boolean) as string[];
    const top = nums.reduce((a, b) => (ROMAN.indexOf(b) > ROMAN.indexOf(a) ? b : a));
    const next = ROMAN[ROMAN.indexOf(top) + 1]!;
    const sec = target.replace(/^RSA /, "");
    // The subject heading the bill's other parts on this section use ('Accessory Dwelling Units'), else the given one.
    heading = /^(?:New Paragraph; )?([^;.]+)[;.]/.exec(amend.at(-1)!.lead)?.[1] ?? heading;
    const para: Para = { text: floorText("NH", next, false), clause: FLOOR_CLAUSE_ID, provision: FLOOR_ID, new: true };
    const i = parts.findIndex((x) => x.kind === "effective");
    parts.splice(i, 0, { id: "floor", label: "", kind: "amend", target,
      lead: `New Paragraph; ${heading}; Minimum Standards. Amend RSA ${sec} by inserting after paragraph ${top} the following new paragraph:`, paras: [para] });
    parts.forEach((x, k) => { x.label = `${k + 1}`; });
  }
  prov.push(provRow("NH", year));
}
