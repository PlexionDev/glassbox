import assert from "node:assert/strict";
import { test } from "node:test";
import { parseView } from "../../app/lib/workspace.ts";
import { returnLinks, selectionLinks } from "../../app/src/components/selectionLinks.ts";

const url = (href: string) => new URL(href, "https://example.org");
const area = { kind: "house", id: "029" } as const;
const input = { state: "PA", policy: "hb2185", economy: "expansion", geo: area } as const;

test("Compare and Guided preserve the published selection for a return to the district", () => {
  const links = selectionLinks("/demo/", { ...input, compareWith: "tod" });
  assert.equal(url(links["compare/"]!).searchParams.get("picks"), "hb2185,tod");
  assert.equal(url(links["guided/"]!).searchParams.get("choice"), "hb2185");
  for (const path of ["compare/", "guided/"]) {
    const page = url(links[path]!);
    assert.equal(page.searchParams.get("economy"), input.economy);
    assert.equal(page.searchParams.has("geo"), false);
    const back = returnLinks("/demo/", path, page.search);
    for (const key of ["workspace/", "outputs/"]) {
      const target = url(back[key]!);
      assert.equal(target.pathname, "/demo/" + key);
      const view = parseView(target.search, 2031);
      assert.deepEqual(view.geo, area);
      assert.equal(view.policy, input.policy);
      assert.equal(view.economy, input.economy);
    }
    assert.equal(url(back[""]!).searchParams.get("area"), area.id);
  }
});

test("Changing states cannot reuse a district, and unrelated fields never travel", () => {
  const back = returnLinks("/", "compare/", "?state=NH&picks=adu,middle,fees&returnArea=PA:house:029&claim=private");
  assert.equal(url(back["compare/"]!).searchParams.get("picks"), "adu,middle,fees");
  assert.equal(url(back["workspace/"]!).searchParams.get("geo"), "state");
  assert.equal(url(back[""]!).searchParams.has("area"), false);
  assert.equal(back["outputs/"], undefined);
  for (const link of Object.values(back)) assert.doesNotMatch(link, /private|029/);
});

test("Presenter preselects the active bill and chamber and never interprets a county as a district", () => {
  const links = selectionLinks("/", { ...input, policy: "sb1346" });
  assert.deepEqual(Object.fromEntries(url(links["present/"]!).searchParams),
    { state: "PA", economy: "expansion", results: "sb1346", chamber: "house", district: "029" });
  const county = selectionLinks("/", { ...input, geo: { kind: "county", id: "42003" } });
  assert.equal(url(county["present/"]!).searchParams.has("district"), false);
  assert.equal(url(county[""]!).searchParams.get("level"), "counties");
  assert.equal(url(county["outputs/"]!).searchParams.get("geo"), "county:42003");
});

test("Evidence Lab carries only the Pennsylvania policy and economy, with a route back", () => {
  const dest = url(selectionLinks("/demo/", input)["methods/"]!);
  assert.equal(dest.pathname, "/demo/methods/");
  assert.equal(dest.hash, "#lab");
  assert.deepEqual(Object.fromEntries(dest.searchParams), {state:"PA", policy:"hb2185", economy:"expansion", returnArea:"PA:house:029"});
  const back = returnLinks("/demo/", "methods/", dest.search + "&draft=private");
  const view = parseView(url(back["workspace/"]!).search, 2031);
  assert.equal(view.policy, input.policy);
  assert.equal(view.economy, input.economy);
  assert.deepEqual(view.geo, area);
  for (const link of Object.values(back)) assert.doesNotMatch(link, /private/);
  for (const value of ["NH:house:029", "PA:house:draft", "PA:county:06001", "PA:senate:001#note"]) {
    const other = returnLinks("/", "methods/", "?state=PA&policy=hb2185&returnArea=" + encodeURIComponent(value));
    assert.equal(url(other[""]!).searchParams.has("area"), false);
  }
  assert.equal(selectionLinks("/", {...input, state:"OR"})["methods/"], undefined);
  assert.equal(selectionLinks("/", {...input, policy:"custom"})["methods/"], undefined);
});
