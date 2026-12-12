/**
 * Legislators by district (D-442): app/public/bundles/members/<st>.json, built by bills/members.py from the Open States
 * people repository (CC0 1.0), which gathers them from the legislatures' own sites. Allowed fields only (CLAUDE.md
 * section 2) and the neutrality rule (no party label, D-228): name, chamber, district, a link to the member's page on an official site, and the as-of date; an
 * initials avatar is drawn from the name. No votes, no contact fields, no portraits.
 * Inputs/outputs: plain JSON values; no I/O.
 */
export interface Member { /** null where the name matches a restricted-source pattern of the Rules Gate (read on the official page) */ name: string | null; chamber: "house" | "senate" | "unicameral"; district: string; district_id: string | null; official_page: string | null }
export interface MembersFile { schema_version: number; state: string; as_of: string; source: string; fields: string; members: Member[] }

export function membersFor(f: MembersFile | null, chamber: "house" | "senate", districtId: string | null): Member[] {
  if (!f || !districtId) return [];
  // D-460 (states lane): Nebraska's one chamber is recorded as "unicameral" and shown as the Senate; where its record has
  // no district id of ours, its plain district number is matched to the three-digit id the district bundles use
  const ch = (m: Member) => (m.chamber === "unicameral" ? "senate" : m.chamber);
  return f.members.filter((m) => memberDistrictId(m) === districtId && ch(m) === chamber);
}
/** The district id a member matches: its own, or for a one-chamber body (Nebraska, the District of Columbia's wards) a
 *  plain number ("12", "Ward 1") as the three-digit id the district files use; null for an at-large seat. */
export function memberDistrictId(m: Member): string | null {
  if (m.district_id) return m.district_id;
  const n = m.chamber === "unicameral" ? /^(?:ward\s*)?(\d+)$/i.exec(String(m.district ?? "").trim()) : null;
  return n ? n[1]!.padStart(3, "0") : null;
}
/** Front lane: the members listed for the whole state on the map. Always the at-large seats (the District of Columbia's
 *  chair and at-large members); where the state has no district map to click (the District of Columbia), every member,
 *  at-large seats first, then by district number. */
export function stateLevelMembers(f: MembersFile | null, noDistrictMap: boolean): Member[] {
  if (!f) return [];
  const atLarge = atLargeMembers(f);
  if (!noDistrictMap) return atLarge;
  const rest = f.members.filter((m) => !atLarge.includes(m)).sort((a, b) => (memberDistrictId(a) ?? "").localeCompare(memberDistrictId(b) ?? "") || String(a.district).localeCompare(String(b.district)));
  return [...atLarge, ...rest];
}
/** D-460: members elected at large (the District of Columbia's council chair and at-large members: no district id),
 *  shown as "at large" in the District's readings. */
export function atLargeMembers(f: MembersFile | null): Member[] {
  return f ? f.members.filter((m) => m.district_id === null && (m.district == null || /large|chair/i.test(String(m.district)))) : [];
}
export const AT_LARGE = "at large";
export function initials(name: string): string {
  const parts = name.replace(/[.,]/g, " ").split(/\s+/).filter((p) => p && !/^(jr|sr|ii|iii|iv)$/i.test(p));
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1]![0] : "")).toUpperCase();
}
export const MEMBERS_SOURCE = "Open States people data (CC0), gathered from the legislature's own records";
