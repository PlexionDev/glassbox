/**
 * Withdrawn statute variants (D-444).
 *
 * What: the lever variants whose statute text came only from a page the access gate (pipeline/source_access.py) refuses:
 *       Texas capitol.texas.gov /tlodocs/ and /BillLookup/ (its robots rules) and Idaho legislature.idaho.gov (the
 *       AI-agent rule when the law corpus read it). No allowed official host carries the same text, so the register
 *       entries, their local copies and these variants are withdrawn: cli/run.ts refuses them and no run lists them.
 *       Their terms stay in the frozen model code (model/src), unused.
 * Why:  a refused page must not stand as the source of anything the tool shows (validation/provenance_access_replay.json).
 */
export const WITHDRAWN_VARIANTS: Record<string, { variants: string[]; register: string[]; why: string }> = {
  "commercial-by-right": { variants: ["tx"], register: ["TX-SB840-2025"], why: "Texas SB 840" },
  "lot-size-cap": { variants: ["tx_sb15", "id_s1352"], register: ["TX-SB15-2025", "ID-S1352-2026"], why: "Texas SB 15, Idaho S 1352" },
  "single-stair": { variants: ["tx_sb2835", "id_h706"], register: ["TX-SB2835-2025", "ID-H0706-2026"], why: "Texas SB 2835, Idaho H 706" },
  manufactured: { variants: ["id_h800"], register: ["ID-H800-2026"], why: "Idaho H 800" },
};

export const isWithdrawn = (flag: string, variant: string): boolean => WITHDRAWN_VARIANTS[flag]?.variants.includes(variant) ?? false;
