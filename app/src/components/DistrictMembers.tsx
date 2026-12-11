/**
 * The legislators of the district in scope (D-442), mountable in any district panel: name with an initials avatar,
 * a link to the member's official page (no party label: the neutrality rule), and the as-of date of the record (lib/members.ts). Benefit to the
 * district, never votes: no votes, contact fields or portraits are shown.
 * a11y lane (docs/ACCESSIBILITY-CHECK.md): the same panel in the 3D map's and the district map's district readings. It is never blank: while the
 * record loads, when it cannot be read, when the seat has no member in it, or when a name is withheld, it says so plainly.
 */
import { useEffect, useState } from "react";
import { MEMBERS_SOURCE, initials, membersFor, stateLevelMembers, type MembersFile } from "../../lib/members.ts";
import { longDate } from "../../lib/billWatch.ts";
import { fetchReader } from "../../lib/loader.ts";

/** The members record of a state: null while loading, the file, or "failed" when it could not be read. */
export function useMembersRecord(state: string | null, base: string = import.meta.env.BASE_URL): MembersFile | null | "failed" {
  const [f, setF] = useState<{ state: string; f: MembersFile | "failed" } | null>(null);
  useEffect(() => {
    if (!state) return;
    let live = true;
    fetchReader(`${base}bundles/members`).json(`${state.toLowerCase()}.json`)
      .then((x) => live && setF({ state, f: x as MembersFile }))
      .catch(() => live && setF({ state, f: "failed" }));
    return () => { live = false; };
  }, [state, base]);
  return f && f.state === state ? f.f : null;
}

export function useMembers(state: string, base: string = import.meta.env.BASE_URL): MembersFile | null {
  const r = useMembersRecord(state, base);
  return r === "failed" ? null : r;
}

/** The plain line shown when there is no member to list (loading, unreadable record, vacant seat). Exported for tests. */
export function noMemberLine(kind: "loading" | "failed" | "vacant", districtName: string, asOf?: string): string {
  if (kind === "loading") return `Reading the member record for ${districtName}.`;
  if (kind === "failed") return `The member record could not be read, so no member is shown for ${districtName}. The legislature's own site lists every member.`;
  return `No current member is listed for ${districtName} in the record dated ${asOf ? longDate(asOf) : "of this build"} (a vacant seat, or a district drawn differently in the record).`;
}

export function DistrictMembers({ f, chamber, districtId, districtName, failed = false, heading }: {
  f: MembersFile | null; chamber: "house" | "senate"; districtId: string | null; districtName: string; failed?: boolean; heading?: string;
}) {
  if (!districtId) return null;
  const title = heading ? <h3 className="dm-title">{heading}</h3> : null;
  if (!f) {
    return (
      <div className="dm" data-district-members={failed ? "failed" : "loading"}>
        {title}
        <p className="ws-note">{noMemberLine(failed ? "failed" : "loading", districtName)}</p>
      </div>
    );
  }
  const ms = membersFor(f, chamber, districtId);
  return (
    <div className="dm" data-district-members={ms.length}>
      {title}
      {ms.length === 0
        ? <p className="ws-note">{noMemberLine("vacant", districtName, f.as_of)}</p>
        : <ul className="dm-list">{ms.map((m) => (
          <li key={`${m.name}-${m.district}`} className="dm-item">
            <span className="dm-avatar" aria-hidden="true">{m.name ? initials(m.name) : "?"}</span>
            <span><strong>{m.name ?? "Name not shown here; read it on the official page"}</strong>{m.official_page
              ? <> <a href={m.official_page} rel="noopener noreferrer" target="_blank">View official page<span className="visually-hidden"> for {m.name ?? districtName} (opens in a new tab)</span></a></>
              : !m.name && <> (no official page in the record)</>}</span>
          </li>
        ))}</ul>}
      <p className="ws-note">{MEMBERS_SOURCE}, as of {longDate(f.as_of)}.</p>
    </div>
  );
}

/** Front lane: members listed for the whole state (at-large seats; every member where there is no district map, as in
 *  the District of Columbia), each with its seat in words. Nothing when the record has none. */
export function StateMembers({ f, noDistrictMap, heading }: { f: MembersFile | null; noDistrictMap: boolean; heading: string }) {
  const ms = stateLevelMembers(f, noDistrictMap);
  if (!f || !ms.length) return null;
  return (
    <div className="dm" data-state-members={ms.length}>
      <h3 className="dm-title">{heading}</h3>
      <ul className="dm-list">{ms.map((m) => (
        <li key={`${m.name}-${m.district}`} className="dm-item">
          <span className="dm-avatar" aria-hidden="true">{m.name ? initials(m.name) : "?"}</span>
          <span><strong>{m.name ?? "Name not shown here; read it on the official page"}</strong>{m.district ? <> ({m.district})</> : null}{m.official_page
            ? <> <a href={m.official_page} rel="noopener noreferrer" target="_blank">View official page<span className="visually-hidden"> for {m.name ?? m.district} (opens in a new tab)</span></a></>
            : null}</span>
        </li>
      ))}</ul>
      <p className="ws-note">{MEMBERS_SOURCE}, as of {longDate(f.as_of)}.</p>
    </div>
  );
}
