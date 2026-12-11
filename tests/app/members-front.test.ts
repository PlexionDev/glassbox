// Front lane, districts lane's request: one-chamber members ("unicameral") sit on the Senate-district side, so
// Nebraska's members and the District of Columbia's ward members show; DC's chair and at-large members (no district id)
// are listed for the whole District.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { memberDistrictId, membersFor, stateLevelMembers, type MembersFile } from "../../app/lib/members.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const f = (members: MembersFile["members"]): MembersFile => ({ schema_version: 1, state: "XX", as_of: "2026-11-26", source: "s", fields: "f", members });
const dc = f([
  { name: "W2", chamber: "unicameral", district: "Ward 2", district_id: null, official_page: null },
  { name: "Chair", chamber: "unicameral", district: "Chairman", district_id: null, official_page: null },
  { name: "W1", chamber: "unicameral", district: "Ward 1", district_id: null, official_page: null },
  { name: "AL", chamber: "unicameral", district: "At-Large", district_id: null, official_page: null },
]);

test("unicameral members are on the Senate-district side: Nebraska numbers and DC wards match three-digit ids", () => {
  const ne = f([{ name: "A", chamber: "unicameral", district: "7", district_id: null, official_page: null }]);
  assert.deepEqual(membersFor(ne, "senate", "007").map((m) => m.name), ["A"]);
  assert.deepEqual(membersFor(ne, "house", "007"), []);
  assert.deepEqual(membersFor(dc, "senate", "001").map((m) => m.name), ["W1"]);
  assert.deepEqual(membersFor(dc, "senate", "002").map((m) => m.name), ["W2"]);
  assert.equal(memberDistrictId(dc.members[1]!), null, "the chair has no district");
  // a two-chamber state's member is never matched by a bare number
  assert.equal(memberDistrictId({ name: "H", chamber: "house", district: "1", district_id: null, official_page: null }), null);
});

test("DC: chair and at-large members are listed for the whole District, then the wards in order", () => {
  assert.deepEqual(stateLevelMembers(dc, false).map((m) => m.name), ["Chair", "AL"]);
  assert.deepEqual(stateLevelMembers(dc, true).map((m) => m.name), ["Chair", "AL", "W1", "W2"]);
  assert.deepEqual(stateLevelMembers(null, true), []);
  const fd = readFileSync(join(ROOT, "app/src/components/hero/FrontDoor.tsx"), "utf8");
  assert.match(fd, /useMembersRecord\(\(pages && level !== "counties"\) \|\| NO_DISTRICTS\.has\(sel\) \? sel : null\)/);
  assert.match(fd, /<StateMembers f=\{membersRec\} noDistrictMap heading=/);
});
