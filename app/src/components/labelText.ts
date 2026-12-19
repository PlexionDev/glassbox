/** Label text for figures. The label a district figure carries: its reform's, read from the state's own answers.json, with the locked ADU
 *  figures, so a district page shows the card's label for any bill (DistrictFigure.tsx renders it). */
import { resultLabel, type LockedAdu } from "../../lib/resultLabels.ts";

/** Scenario id (a choice id in the state's answers.json) to its reform. */
export type Mechanisms = ReadonlyMap<string, string>;
export const mechanismsOf = (choices: readonly { id: string; mechanism: string }[]): Mechanisms => new Map(choices.map((c) => [c.id, c.mechanism]));
export const districtMechanism = (id: string, m: Mechanisms) => m.get(id) ?? id;
export const districtLabel = (id: string, m: Mechanisms, adu: LockedAdu | null) => resultLabel({ mechanism: districtMechanism(id, m) }, adu);

/** Compare's Show the math title for the current-law figure: its own name, never a reform's. */
export const currentLawHeading = (state: string) => `Current law, homes permitted in ${state} with no reform`;
