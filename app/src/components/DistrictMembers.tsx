/**
 * The legislators of the district in scope (D-442), mountable in any district panel: name with an initials avatar,
 * a link to the member's official page (no party label: the neutrality rule), and the as-of date of the record (lib/members.ts). Benefit to the
 * district, never votes: no votes, contact fields or portraits are shown.
 */
import { useEffect, useState } from "react";
import { MEMBERS_SOURCE, initials, membersFor, type MembersFile } from "../../lib/members.ts";
import { longDate } from "../../lib/billWatch.ts";
import { fetchReader } from "../../lib/loader.ts";

export function useMembers(state: string, base: string = import.meta.env.BASE_URL): MembersFile | null {
  const [f, setF] = useState<MembersFile | null>(null);
  useEffect(() => {
    let live = true;
    fetchReader(`${base}bundles/members`).json(`${state.toLowerCase()}.json`).then((x) => live && setF(x as MembersFile)).catch(() => live && setF(null));
    return () => { live = false; };
  }, [state, base]);
  return f;
}

export function DistrictMembers({ f, chamber, districtId, districtName }: { f: MembersFile | null; chamber: "house" | "senate"; districtId: string | null; districtName: string }) {
  if (!f || !districtId) return null;
  const ms = membersFor(f, chamber, districtId);
  return (
    <div className="dm" data-district-members={ms.length}>
      {ms.length === 0
        ? <p className="ws-note">No current member is listed for {districtName} in the record dated {longDate(f.as_of)} (a vacant seat, or a district drawn differently in the record).</p>
        : <ul className="dm-list">{ms.map((m) => (
          <li key={`${m.name}-${m.district}`} className="dm-item">
            <span className="dm-avatar" aria-hidden="true">{m.name ? initials(m.name) : ""}</span>
            <span><strong>{m.name ?? "Name on the official page"}</strong>{m.official_page && <> <a href={m.official_page} rel="noopener noreferrer" target="_blank">View official page</a></>}</span>
          </li>
        ))}</ul>}
      <p className="ws-note">{MEMBERS_SOURCE}, as of {longDate(f.as_of)}.</p>
    </div>
  );
}
