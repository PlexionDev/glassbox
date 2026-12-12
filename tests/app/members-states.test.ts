// D-460 (states lane): Nebraska's one-chamber members match its Senate districts; DC's at-large members are found.
import { test } from "node:test";
import assert from "node:assert/strict";
import { atLargeMembers, membersFor, type MembersFile } from "../../app/lib/members.ts";

const f = (members: MembersFile["members"]): MembersFile => ({ schema_version: 1, state: "XX", as_of: "2026-11-26", source: "s", fields: "f", members });

test("Nebraska: unicameral members are the Senate; a plain district number matches the three-digit id", () => {
  const ne = f([{ name: "A", chamber: "unicameral", district: "1", district_id: null, official_page: null }, { name: "B", chamber: "unicameral", district: "12", district_id: "012", official_page: null }]);
  assert.deepEqual(membersFor(ne, "senate", "001").map((m) => m.name), ["A"]);
  assert.deepEqual(membersFor(ne, "senate", "012").map((m) => m.name), ["B"]);
  assert.deepEqual(membersFor(ne, "house", "001"), []);
});

test("other states: a member with no district id of ours is never matched by number", () => {
  const s = f([{ name: "C", chamber: "house", district: "1", district_id: null, official_page: null }]);
  assert.deepEqual(membersFor(s, "house", "001"), []);
});

test("DC: the chair and at-large members (no district id) are the at-large list", () => {
  const dc = f([{ name: "Chair", chamber: "unicameral", district: "Chairman", district_id: null, official_page: null },
    { name: "AL", chamber: "unicameral", district: "At-Large", district_id: null, official_page: null },
    { name: "W1", chamber: "unicameral", district: "Ward 1", district_id: null, official_page: null }]);
  assert.deepEqual(atLargeMembers(dc).map((m) => m.name), ["Chair", "AL"]);
});
