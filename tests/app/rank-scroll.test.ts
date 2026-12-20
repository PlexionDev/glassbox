import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { revealRank } from "../../app/src/components/workspace/rankScroll.ts";

function position(top: number, height: number, scroll = 0, clientHeight = 400) {
  const list = {
    scrollTop: scroll, clientHeight, clientTop: 1,
    getBoundingClientRect: () => ({ top: 99 }),
    querySelector: () => ({ getBoundingClientRect: () => ({ height: 40 }) }),
  };
  const row = { getBoundingClientRect: () => ({ top, height, bottom: top + height }) };
  revealRank(list as unknown as HTMLDivElement, row as unknown as HTMLTableRowElement);
  return list.scrollTop;
}

test("Selections below the fold and behind the sticky header are revealed inside the list", () => {
  assert.equal(position(710, 40), 410);
  assert.equal(position(122, 60, 600), 432);
  assert.equal(position(475, 50), 180);
});

test("Visible rows and closed map chapters do not move", () => {
  assert.equal(position(140, 42, 218), 218);
  assert.equal(position(458, 42, 218), 218);
  assert.equal(position(900, 50, 218, 0), 218);
});

test("The workspace renders the complete ranking and watches the list when the map chapter opens", () => {
  const code = readFileSync(new URL("../../app/src/components/workspace/ScopePanel.tsx", import.meta.url), "utf8");
  assert.match(code, /ranked\.map\(/);
  assert.doesNotMatch(code, /ranked\.slice\(|Show the top/);
  assert.match(code, /observer\.observe\(list\)/);
  assert.match(code, /aria-current=\{r.id === selId/);
});
