import test from "node:test";
import assert from "node:assert/strict";
import { hearingBrief, resultLink, shareCard, type ShareInput } from "../../app/lib/handOn.ts";
import { layout, PAGE, paint, pdfBytes, pdfText, pngSize, textWidth } from "../../app/lib/onePage.ts";
import { locator } from "../../app/lib/briefLocator.ts";
import { parseView } from "../../app/lib/workspace.ts";
import { showDistrictCaveat, DISTRICT_CAVEAT, DISTRICT_SPLIT_LIMIT } from "../../app/lib/select.ts";
import type { AnswersFile, Choice } from "../../app/lib/answers.ts";

// Synthetic quantiles and run names intentionally differ from the published example.
const state = { p10: 300, p50: 630, p90: 820 };
const condition = { five_year: state, baseline_five_year: { p10: 5100, p50: 6400, p90: 8800 } };
const choice = {
  kind: "bill", id: "hb_test", label: "Test bill (ADU)", mechanism: "adu", scenario: "adu_all_types",
  run: "trial", conditions: { typical: condition, downturn: condition },
} as unknown as Choice;
const answers = {
  state: "Pennsylvania", state_abbr: "PA", choices: [choice], forecast_years: [2027, 2028, 2029, 2030, 2031],
  runs: { trial: { run_id: "trial-id", model_code_sha256: "sample-model" } },
} as unknown as AnswersFile;
const outline = { type: "Polygon", coordinates: [[[-80, 39], [-75, 39], [-75, 42], [-80, 42], [-80, 39]]] };
const input: ShareInput = {
  answers, choice, economy: "downturn", adu: null, made: new Date("2026-12-19T00:00Z"),
  billStatus: "Session ended.", outline, link: null, modelVersion: "fixture-only",
  area: {
    name: "House District 4", id: "004", level: "house", members: ["Member Name"], runId: "local-id",
    marker: { lon: -78, lat: 40 }, q: { p10: 12, p50: 35, p90: 87 },
  },
};
const site = "https://glassbox.org";
const link = site + "/?state=PA&bill=hb_test&economy=downturn&level=house&area=004";

test("The public result is reconstructed from the selected state, policy, economy and area", () => {
  assert.equal(resultLink(input, undefined, site), link);
  assert.equal(resultLink(input, site + "/", "http://localhost"), link);
  assert.equal(resultLink({ ...input, economy: "typical", area: null }, site), site + "/?state=PA&bill=hb_test");
  for (const level of ["house", "senate", "counties"] as const) {
    const area = { ...input.area!, level };
    assert.equal(resultLink({ ...input, area }, site), link.replace("house", level));
  }
  assert.equal(resultLink({ ...input, area: { ...input.area!, id: undefined } }, site), null);
  const privateUrl = link + "&draft=secret";
  assert.equal(shareCard({ ...input, link: privateUrl })!.brief!.link, link);
  assert.equal(shareCard({ ...input, link: "https://preview.example/" })!.brief!.link, null);
  for (const unsafe of ["http://localhost", "https://127.0.0.1", "https://preview.example", site + "/?draft=text", site + "#private"]) {
    assert.equal(resultLink(input, unsafe), null);
    assert.equal(resultLink(input, undefined, unsafe), null);
  }
});

test("Both PDFs preserve the warning, local and state figures, limitations, run IDs and two clickable links", () => {
  for (const build of [hearingBrief, shareCard]) {
    const page = build({ ...input, link })!;
    const laid = layout(page);
    assert.ok(laid.map?.dot);
    assert.ok(laid.height <= PAGE.height);
    for (const l of laid.lines) {
      assert.ok(l.x + textWidth(l.text, l.size, l.bold) <= PAGE.width - PAGE.margin + .1);
      assert.ok(l.y <= PAGE.height - PAGE.margin);
    }
    const pdf = pdfBytes(page, input.made);
    assert.deepEqual(pdfText(pdf), laid.lines.map(l => l.text));
    const content = pdfText(pdf).join(" ");
    assert.match(content, /Session ended.*Likely high.*35 additional homes permitted/);
    assert.match(content, /Between 12 and 87 in four of every five of the model's simulated futures/);
    assert.match(content, /Statewide, Pennsylvania: about 630/);
    assert.match(content, /Member Name/);
    assert.match(content, /District ranges likely understate uncertainty/);
    assert.match(content, /conversions and junior ADUs/);
    assert.match(content, /trial-id and local-id.*sample-model.*fixture-only/);
    assert.deepEqual(laid.links?.map(a => a.url), [link, link]);
    const source = new TextDecoder().decode(pdf);
    assert.equal(source.split("/Subtype /Link").length - 1, 2);
    assert.equal(source.split("/URI (" + link + ")").length - 1, 2);
    assert.equal(page.blocks.filter(b => b.kind === "q").length, build === hearingBrief ? 3 : 0);
  }
});

test("PNG layout uses the published quantiles and no invented curve or locator", () => {
  const page = shareCard({ ...input, link, outline: undefined })!;
  page.brief!.type = "image";
  const { width, height, laid } = pngSize(page);
  assert.equal(laid.map, undefined);
  assert.ok(laid.lines.some(l => l.text === "Middle estimate"));
  const lines: string[] = [];
  const drawn = paint({ fillStyle: "", font: "", textBaseline: "", fillRect() {},
    fillText(text, _x, y) { assert.ok(y < height); lines.push(text); } }, page);
  assert.deepEqual({ width, height }, drawn);
  assert.deepEqual(lines, laid.lines.map(l => l.text));
  assert.equal(locator(outline, { lon: 100, lat: 10 }, 1, 1, 10, 10), null);
});

test("No range bar for unavailable results, excluded areas or equal endpoints", () => {
  const unavailable = hearingBrief({ ...input, choice: { ...choice, not_available: "Missing data" } })!;
  assert.equal(unavailable.blocks.some(b => b.kind === "figure"), false);
  for (const q of [null, { p10: 0, p50: 0, p90: 0 }]) {
    const page = shareCard({ ...input, area: { ...input.area!, level: "counties", q } })!;
    const laid = layout(page);
    assert.equal(laid.links?.length, 0);
    assert.ok(!laid.lines.some(l => /Middle estimate|District ranges/.test(l.text)));
  }
  assert.equal(shareCard({ ...input, economy: "expansion" }), null);
});

test("The upper-end warning stays ahead of the smaller estimate on a missing-middle result", () => {
  const upper = { ...choice, label: "Test reform", mechanism: "missing_middle", scenario: "missing_middle_benchmark" } as Choice;
  const page = hearingBrief({ ...input, choice: upper, area: null })!;
  const { lines } = layout(page);
  const before = lines.findIndex(l => l.text.includes("Tests show the model runs high"));
  const figure = lines.findIndex(l => l.text === "630");
  assert.ok(before >= 0 && before < figure);
  assert.ok(lines[figure]!.size <= 19);
  assert.match(lines.map(l => l.text).join(" "), /Treat the figure as an upper end/);
  assert.match(lines.map(l => l.text).join(" "), /No public link/);
});

test("Workspace links reopen the exact geography, economy and policy through the real view parser", () => {
  const published = { ...choice, id: "hb2186" };
  for (const level of ["house", "senate", "counties", "state"] as const) {
    const area = level === "state" ? null : { ...input.area!, level, id: level === "counties" ? "42003" : "029" };
    const request = { ...input, choice: published, area, workspace: true };
    const result = resultLink(request, site)!;
    const url = new URL(result);
    assert.equal(url.pathname, "/workspace/");
    const view = parseView(url.search, 2031);
    assert.deepEqual(view.geo, { kind: level === "counties" ? "county" : level, id: area?.id ?? null });
    assert.equal(view.policy, published.id);
    assert.equal(view.economy, input.economy);
    assert.equal(view.state, input.answers.state_abbr);
    const page = hearingBrief({ ...request, link: result })!;
    assert.deepEqual(layout(page).links?.map(item => item.url), [result, result]);
  }
});

test("Only the adopted district allocation releases the warning and there is one record per ADU document", () => {
  const evidence = "Track record from the published evidence.";
  for (const allocation_experiment of ["E-181", "older", undefined]) {
    const area = { ...input.area!, caution: showDistrictCaveat({ allocation_experiment }) };
    for (const build of [shareCard, hearingBrief]) {
      const page = build({ ...input, area, evidence, track: evidence })!;
      const text = pdfText(pdfBytes(page, input.made)).join(" ");
      assert.equal(text.includes(DISTRICT_CAVEAT), allocation_experiment !== "E-181");
      assert.equal(text.includes(DISTRICT_SPLIT_LIMIT), allocation_experiment === "E-181");
      assert.equal(text.split(evidence).length - 1, 1);
      assert.ok(text.indexOf(evidence) < text.indexOf("35 additional homes permitted"));
    }
  }
});
