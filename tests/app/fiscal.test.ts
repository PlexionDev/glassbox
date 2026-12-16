// Public budgets (win plan N7, W8a; D-357): the fiscal bundles are pruned copies of validation/fiscal at the same
// pointers; the panel model (lib/fiscal.ts) shows revenue and costs by level of government in both readings, never an
// all-levels net, the state's costs as "not counted", lines without published rates as "not available", districts
// and states without fiscal figures as "not available"; every figure it shows reads back from the bundle and from
// validation/fiscal at the same pointer; and the district report and research paper carry the section (the briefing memo
// points to the district report for it, D-371).
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { FISCAL_STATES, FISCAL_TEXT, LEVELS, districtFile, fiscalAbbr, fiscalView, get, isMiddle, marketValueSchool, parseFiscal, scenarioFor, signRows, signSentence, type Cell, type FCite, type FiscalBundle, type FiscalView } from "../../app/lib/fiscal.ts";
import { BANNED, checkDoc, docHtml, figuresOf, segsText, type Seg } from "../../app/lib/outputs/doc.ts";
import { generate, makeCtx, type DocKind } from "../../app/lib/outputs/generate.ts";
import type { Geo, PolicyId } from "../../app/lib/workspace.ts";
import { bundles, CSS } from "../../app/scripts/build-outputs.ts";
import { buildFiscal, FISCAL_BUNDLES } from "../../app/scripts/build-fiscal.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const raw = (p: string) => readFileSync(join(ROOT, p));
const bundle = (abbr: string): FiscalBundle => parseFiscal(JSON.parse(raw(`app/public/bundles/${abbr}/fiscal.json`).toString("utf8")));
const source = (fips: string) => JSON.parse(raw(`validation/fiscal/fiscal_${fips}.json`).toString("utf8")) as unknown;
const FIPS: Record<string, string> = { pa: "42", in: "18", ks: "20", nh: "33", ok: "40" };
const STATE = { kind: "state", id: null };
const ok = (v: ReturnType<typeof fiscalView>): FiscalView => { assert.ok(v.ok, v.ok ? "" : v.why); return v as FiscalView; };

function cellsOf(v: FiscalView): Cell[] {
  return [
    ...v.readings.flatMap((r) => r.rows.flatMap((x) => [x.revenue, x.costs, x.net])),
    ...v.oneTime.map((o) => o.cell), ...v.lines.map((l) => l.cell),
    ...v.sensitivities.flatMap((s) => s.rows.flatMap((x) => [x.revenue, x.costs])),
  ];
}
const figs = (v: FiscalView): FCite[] => [...cellsOf(v).flatMap((c) => ("fig" in c ? [c.fig] : [])), ...(v.homes ? [v.homes] : [])];
const ptrAt = (doc: unknown, ptr: string): unknown => ptr.slice(1).split("/").reduce<unknown>((x, t) => (x as Record<string, unknown>)?.[t.replace(/~1/g, "/").replace(/~0/g, "~")], doc);

test("each fiscal bundle is current, records its source checksum, and keeps every source value at its pointer", () => {
  for (const s of FISCAL_BUNDLES) {
    const b = bundle(s.abbr);
    assert.equal(b._bundle.source.path, `validation/fiscal/fiscal_${s.fips}.json`);
    assert.equal(b._bundle.source.sha256, createHash("sha256").update(raw(b._bundle.source.path)).digest("hex"), `${s.abbr}: source checksum`);
    assert.equal(JSON.stringify(b) + "\n", JSON.stringify(buildFiscal(s.fips)) + "\n", `${s.abbr}: rebuild matches (node app/scripts/build-fiscal.ts)`);
    const src = source(s.fips) as Record<string, unknown>;
    for (const k of Object.keys(src)) if (k !== "crosscheck_school_millage") assert.ok(k in b, `${s.abbr}: ${k} kept`);
    assert.deepEqual(b.cautions, src.cautions);
    assert.deepEqual(b.scenarios, src.scenarios);
  }
  assert.deepEqual(Object.keys(FISCAL_STATES).sort(), ["IN", "KS", "NH", "OK", "PA"]); // D-406: New Hampshire added; Oklahoma after D-415
});

test("every figure the panel shows reads back from the bundle and from validation/fiscal at the same pointer", () => {
  const cases: [string, string, { kind: string; id: string | null }][] = [
    ["pa", "hb2185", STATE], ["pa", "hb2186", { kind: "county", id: "42003" }], ["pa", "current", STATE], ["pa", "fees", STATE], ["pa", "sb1346", { kind: "county", id: "42101" }],
    ["in", "current", STATE], ["in", "adu", STATE], ["ks", "current", STATE], ["ks", "middle", STATE],
    ["nh", "current", STATE], ["nh", "adu", STATE], ["nh", "current", { kind: "county", id: "33011" }], ["ok", "current", STATE], ["ok", "middle", STATE], ["ok", "current", { kind: "county", id: "40109" }],
  ];
  for (const [abbr, policy, geo] of cases) {
    const b = bundle(abbr);
    const src = source(FIPS[abbr]!);
    const v = ok(fiscalView(b, policy, geo, abbr));
    const fs = figs(v);
    assert.ok(fs.length > 10, `${abbr} ${policy}: ${fs.length} figures`);
    for (const f of fs) {
      const at = get(b, f.ptr) as Record<string, number>;
      assert.deepEqual([at.p10, at.p50, at.p90], f.q, `${abbr} ${policy} ${f.ptr}: bundle`);
      const s = ptrAt(src, f.ptr) as Record<string, number>;
      assert.deepEqual([s.p10, s.p50, s.p90], f.q, `${abbr} ${policy} ${f.ptr}: validation/fiscal`);
      assert.ok(f.q[0] <= f.q[1] && f.q[1] <= f.q[2], `${f.ptr}: ordered`);
    }
  }
});

test("no all-levels net anywhere: the panel never reads a sum across levels, and each reading's net is read from its own stored block", () => {
  for (const abbr of ["pa", "in", "ks"]) {
    const b = bundle(abbr);
    for (const key of Object.keys(b.scenarios)) {
      const policy = { current_law: "current", adu_benchmark: "adu", missing_middle_benchmark: "middle", parking_benchmark: "parking", tod_benchmark: "tod", fee_benchmark: "fees" }[key] ?? key;
      const v = ok(fiscalView(b, policy, STATE, abbr));
      for (const f of figs(v)) assert.doesNotMatch(f.ptr, /sum_across_levels/, `${abbr} ${key}`);
      for (const r of v.readings) for (const x of r.rows) {
        if ("fig" in x.net) {
          assert.equal(x.net.fig.ptr, r.isDefault ? `${v.base}/annual_net_by_level_at_build_out/${x.level}`
            : v.area === "county" ? `${v.base}/gross_reading/annual_net_at_build_out/${x.level}` : `${v.base}/by_attribution/${r.id}/annual_net_at_build_out/${x.level}`, `${abbr} ${key}`);
          assert.notEqual(x.level, "state");
        }
      }
    }
  }
  const src = readFileSync(join(ROOT, "app/src/components/FiscalPanel.tsx"), "utf8") + readFileSync(join(ROOT, "app/lib/fiscal.ts"), "utf8");
  assert.doesNotMatch(src.replace(/\/\*\*[\s\S]*?\*\//g, ""), /sum_across_levels/);
});

test("both readings are shown for every local level; the state shows revenue only, with costs not counted", () => {
  const v = ok(fiscalView(bundle("pa"), "hb2185", STATE, "Pennsylvania"));
  assert.deepEqual(v.readings.map((r) => [r.id, r.label]), [["net_new", "New residents only"], ["gross", "Every occupant counted"]]);
  assert.equal(v.readings.find((r) => r.isDefault)!.id, "net_new");
  for (const r of v.readings) {
    assert.deepEqual(r.rows.map((x) => x.level), LEVELS.map((l) => l.id));
    const st = r.rows.find((x) => x.level === "state")!;
    assert.deepEqual(st.costs, { text: "not counted" });
    assert.ok("text" in st.net && /no state net/.test(st.net.text));
    assert.ok("fig" in st.revenue);
    for (const x of r.rows.filter((y) => y.level !== "state")) assert.ok("fig" in x.revenue && "fig" in x.costs, `${r.id} ${x.level}`);
  }
  // the gross reading's net is stored (from the same draws), so each reading shows a net with its range at every local level
  for (const r of v.readings) for (const x of r.rows.filter((y) => y.level !== "state")) assert.ok("fig" in x.net, `${r.id} ${x.level} net`);
  for (const s of v.sensitivities) assert.deepEqual(s.rows.find((x) => x.level === "state")!.costs, { text: "not counted" });
  // the reviews' five sensitivities, each labelled
  for (const id of ["marginal_cost", "average_aid", "multi_home_at_market_value", "occupancy", "renter_turnover"]) {
    const s = v.sensitivities.find((x) => x.id === id);
    assert.ok(s && s.label.length > 20, id);
  }
  // current law: every occupant counted is the default; the net-new reading is not applied, with the stored reason
  const cl = ok(fiscalView(bundle("pa"), "current", STATE, "Pennsylvania"));
  assert.equal(cl.readings.find((r) => r.isDefault)!.id, "gross");
  assert.match(cl.readings.find((r) => r.id === "net_new")!.note ?? "", /^not applied/);
});

test("Indiana: lines without published rates read not available; Kansas reads its recorded rates (item 15); Oklahoma and New Hampshire read not available; districts and the documented-fee cut have their own figures (D-402)", () => {
  {
    const v = ok(fiscalView(bundle("ks"), "current", STATE, "Kansas"));
    assert.equal(v.ratesMissing, null);
    for (const key of ["sales", "income"]) {
      const l = v.lines.find((x) => x.level === "state" && x.label.toLowerCase().startsWith(key))!;
      assert.ok(l && "fig" in l.cell, `ks ${key}`);
    }
    const rt = v.lines.find((x) => x.level === "state" && /transfer/i.test(x.label))!;
    assert.ok(rt && "text" in rt.cell && /^not counted/.test(rt.cell.text));
  }
  for (const abbr of ["in"]) {
    const v = ok(fiscalView(bundle(abbr), "current", STATE, abbr));
    // D-416: each line says why its rate is not read (the state sites' terms and robots), not just that none is recorded
    assert.ok(v.stateTaxNotes.some((t) => /terms allow personal use only/.test(t)));
    assert.ok(v.stateTaxNotes.some((t) => /^County local income tax on construction wages: /.test(t)));
    for (const key of ["sales_use_tax_on_materials", "income_tax_on_construction_wages", "realty_transfer_tax_on_resales"]) {
      const l = v.lines.find((x) => x.level === "state" && x.label.toLowerCase().startsWith(key.split("_")[0]!));
      assert.ok(l && "text" in l.cell && /^not worked out/.test(l.cell.text), `${abbr} ${key}`);
    }
    const st = v.readings.find((r) => r.isDefault)!.rows.find((x) => x.level === "state")!;
    assert.ok("text" in st.revenue && /^not worked out/.test(st.revenue.text), `${abbr}: state revenue is not shown as zero`);
    const ot = v.oneTime.find((o) => o.level === "state")!;
    assert.ok("text" in ot.cell && /^not worked out/.test(ot.cell.text));
    const mt = v.lines.find((x) => x.level === "municipality" && /transfer/.test(x.label))!;
    assert.ok("text" in mt.cell && /^not worked out/.test(mt.cell.text));
  }
  { // D-416: New Hampshire levies no sales or wage tax (said so), and counts its state transfer tax
    for (const policy of ["current", "adu", "middle", "parking", "tod", "fees"]) assert.ok(scenarioFor(bundle("nh"), policy), `nh ${policy}`);
    const v = ok(fiscalView(bundle("nh"), "current", STATE, "New Hampshire"));
    for (const key of ["sales", "income"]) {
      const l = v.lines.find((x) => x.level === "state" && x.label.toLowerCase().startsWith(key))!;
      assert.ok(l && "text" in l.cell && l.cell.text === "levies none", `nh ${key}`);
    }
    assert.ok(v.lines.some((x) => x.level === "state" && /transfer/i.test(x.label) && "fig" in x.cell && x.cell.fig.q[1] > 0));
    const mt = v.lines.find((x) => x.level === "municipality" && /transfer/.test(x.label))!;
    assert.ok("text" in mt.cell && mt.cell.text === "levies none");
    const ot = v.oneTime.find((o) => o.level === "state")!;
    assert.ok("text" in ot.cell && ot.cell.text === "levies none");
    assert.ok("fig" in v.readings.find((r) => r.isDefault)!.rows.find((x) => x.level === "state")!.revenue);
    for (const lv of ["county", "municipality"]) {
      const ls = v.lines.find((x) => x.level === lv && /^Local sales tax/.test(x.label))!;
      assert.ok("text" in ls.cell && ls.cell.text === "levies none", `nh ${lv} local sales`);
    }
    assert.ok(v.stateTaxNotes.some((t) => /levies no general sales and use tax/.test(t)) && v.stateTaxNotes.some((t) => /levies no income tax on wages/.test(t)));
    assert.ok(!v.lines.some((l) => "text" in l.cell && /no published|not available/.test(l.cell.text)));
  }
  { // Oklahoma: its published sales tax and brackets are counted; the transfer tax says why it is not
    const v = ok(fiscalView(bundle("ok"), "current", STATE, "Oklahoma"));
    for (const key of ["sales", "income"]) {
      const l = v.lines.find((x) => x.level === "state" && x.label.toLowerCase().startsWith(key))!;
      assert.ok(l && "fig" in l.cell && l.cell.fig.q[1] > 0, `ok ${key}`);
    }
    const rt = v.lines.find((x) => x.level === "state" && /transfer/i.test(x.label))!;
    assert.ok("text" in rt.cell && /^not worked out/.test(rt.cell.text));
    const st = v.readings.find((r) => r.isDefault)!.rows.find((x) => x.level === "state")!;
    assert.ok("text" in st.revenue && /^not worked out/.test(st.revenue.text), "ok: no yearly state revenue counted, so no zero shown");
    assert.ok(v.stateTaxNotes.some((t) => /^Realty transfer tax on resales: /.test(t)));
    // D-417: the schedule note beside the income tax line; county sales tax from the Tax Commission's table, city sales tax says why
    const inc = v.lines.find((x) => x.level === "state" && /^Income tax/.test(x.label))!;
    assert.match(inc.note ?? "", /latest schedule the Oklahoma Tax Commission publishes \(2025\); any later rate change is not counted/);
    const cs = v.lines.find((x) => x.level === "county" && /^Local sales tax/.test(x.label))!;
    assert.ok("fig" in cs.cell && cs.cell.fig.q[1] > 0);
    const ms = v.lines.find((x) => x.level === "municipality" && /^Local sales tax/.test(x.label))!;
    assert.ok("text" in ms.cell && /^not worked out/.test(ms.cell.text));
    assert.ok(v.stateTaxNotes.some((t) => /^City sales tax on materials: /.test(t)));
  }
  { // Kansas: a yearly state revenue with no line reads "none counted", not zero dollars (applies to every state)
    const v = ok(fiscalView(bundle("ks"), "current", STATE, "Kansas"));
    const st = v.readings.find((r) => r.isDefault)!.rows.find((x) => x.level === "state")!;
    assert.ok("text" in st.revenue && st.revenue.text === "none counted");
    const cs = v.lines.find((x) => x.level === "county" && /^Local sales tax/.test(x.label))!;
    assert.ok("fig" in cs.cell && cs.cell.fig.q[1] > 0, "ks county sales tax from Publication KS-1700");
    assert.ok(v.lines.every((x) => !x.note));
  }
  for (const name of ["Rhode Island"]) { // D-406: New Hampshire has budgets from Census and ACS inputs; Oklahoma after D-415
    const v = fiscalView(null, "current", STATE, name);
    assert.ok(!v.ok && v.why === `not worked out for ${name}: no public budget inputs are built for it`);
  }
  for (const kind of ["house", "senate"]) {
    assert.equal((fiscalView(bundle("pa"), "hb2186", { kind, id: "012" }, "Pennsylvania") as { why?: string }).why, "the district figures are loading");
    const dfile = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/fiscal_districts/hb2186.json"), "utf8"));
    const v = ok(fiscalView(bundle("pa"), "hb2186", { kind, id: "012" }, "Pennsylvania", undefined, dfile));
    assert.ok(v.readings[0]!.rows.some((x) => "fig" in x.revenue && x.revenue.fig.file === "app/public/bundles/pa/fiscal_districts/hb2186.json"));
    assert.equal(v.area, "district");
    assert.ok(v.homes && v.readings.every((r) => r.rows.some((x) => "fig" in x.revenue)));
    assert.ok(v.districtNotes!.some((t) => /shared from the county by the district's share of added homes/.test(t)));
    assert.ok(v.districtNotes!.some((t) => /District medians do not add up to the county median/.test(t)));
  }
  const v = ok(fiscalView(bundle("pa"), "fees_documented", STATE, "Pennsylvania"));
  assert.equal(v.scenario, "fee_companion_documented_fees");
  assert.ok(v.lines.some((x) => /documented level after the cut/.test(x.label) && "fig" in x.cell));
  assert.equal(scenarioFor(bundle("pa"), "hb2155")!.key, "parking_benchmark");
});

test("D-545: district public budgets outside Pennsylvania load from the state's own folder and read from its district file", () => {
  assert.equal(fiscalAbbr("20"), "ks");
  assert.equal(fiscalAbbr("11"), "dc");
  assert.equal(districtFile(fiscalAbbr("20"), "current_law"), "app/public/bundles/ks/fiscal_districts/current_law.json");
  for (const [abbr, name] of [["ks", "Kansas"], ["in", "Indiana"], ["ok", "Oklahoma"], ["nh", "New Hampshire"]] as const) {
    const b = bundle(abbr);
    const dpath = districtFile(fiscalAbbr(b.state_fips), "current_law");
    assert.equal(dpath, `app/public/bundles/${abbr}/fiscal_districts/current_law.json`);
    const dfile = JSON.parse(readFileSync(join(ROOT, dpath), "utf8")) as { lower: Record<string, unknown>; upper: Record<string, unknown> };
    for (const [kind, ch] of [["house", "lower"], ["senate", "upper"]] as const) {
      const id = Object.keys(dfile[ch])[0]!;
      const v = ok(fiscalView(b, "current", { kind, id }, name, undefined, dfile));
      assert.equal(v.area, "district");
      assert.ok(v.readings.find((r) => r.isDefault)!.rows.some((x) => "fig" in x.revenue && x.revenue.fig.file === dpath), `${abbr} ${kind}`);
      assert.ok(v.districtNotes!.some((t) => /shared from the county by the district's share of added homes/.test(t)));
    }
  }
});

test("the plain-words framing is neutral: no dashes, no banned words, no loaded phrases, no figures", () => {
  const all = [...Object.values(FISCAL_TEXT).flat()].join(" ");
  assert.doesNotMatch(all, /[–—]/);
  for (const w of BANNED) assert.doesNotMatch(all, w);
  assert.doesNotMatch(all.replace(/they do not recommend/g, ""), /pays? for itself|costs? taxpayers|burden|windfall|drain|boon|should|must|recommend/i);
  assert.doesNotMatch(all, /\d/);
  assert.match(FISCAL_TEXT.check, /consistency check, not validation/);
  assert.match(FISCAL_TEXT.headline, /Homes are the headline/);
  assert.match(FISCAL_TEXT.notCounted, /multiplier/);
  assert.match(FISCAL_TEXT.notCounted, /capital costs/);
  assert.match(FISCAL_TEXT.notCounted, /all state costs/);
});

const GEOS: Geo[] = [{ kind: "state", id: null }, { kind: "county", id: "42003" }, { kind: "house", id: "012" }, { kind: "senate", id: "037" }];
const doc = (geo: Geo, policy: PolicyId, kind: DocKind, user = {}) => { const c = makeCtx(bundles(geo), { geo, policy, economy: "typical", user }); return { c, d: generate(c, kind) }; };
const text = (html: string) => html.replace(/<style>[\s\S]*?<\/style>/, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ");

test("the district report and research paper include the Public budgets section under the same rules; the memo points to the report (D-371)", () => {
  for (const geo of GEOS) for (const policy of ["hb2186", "hb2185"] as PolicyId[]) {
    const t = text(docHtml(doc(geo, policy, "memo").d, CSS));
    assert.doesNotMatch(t, /Public budgets/);
    assert.match(t, /More in the district report for the same place and policy \(District report: [^)]*\): [^.]*public budgets/);
  }
  for (const geo of GEOS) for (const policy of ["hb2186", "hb2185"] as PolicyId[]) for (const kind of ["report", "paper"] as DocKind[]) {
    const { c, d } = doc(geo, policy, kind);
    assert.deepEqual(checkDoc(d, c.r, { yours: false }), [], `${kind} ${geo.kind}`);
    const html = docHtml(d, CSS);
    const t = text(html);
    assert.match(html, /<h2>Public budgets<\/h2>/, `${kind} ${geo.kind}: section`);
    const fis = figuresOf(d).filter((n) => n.src === "fiscal" || n.src === "fiscald");
    for (const n of fis) assert.doesNotMatch(n.ptr, /sum_across_levels/);
    if (geo.kind === "house" || geo.kind === "senate") { assert.match(t, /shared from the county by the district's share of added homes/); assert.ok(fis.length > 10, `${kind} ${geo.kind}: ${fis.length}`); continue; }
    assert.ok(fis.length > 20, `${kind} ${geo.kind}: ${fis.length} fiscal figures`);
    assert.match(t, /new residents only/i);
    assert.match(t, /every occupant counted/i);
    assert.match(t, /State government[^|]*?not counted/);
    assert.match(t, /consistency check, not validation/i);
    assert.match(t, /Which way the remaining biases lean/);
    if (kind === "paper") {
      for (const s of ["Marginal cost", "Average aid", "Market value", "Occupancy", "Renter turnover"]) assert.match(t, new RegExp(s));
      assert.match(t, /Formulas/);
      assert.match(t, /measured/); assert.match(t, /estimated/); assert.match(t, /assumed/);
    }
  }
  // your assumptions: the section says the figures are for the official settings only
  const { c, d } = doc({ kind: "state", id: null }, "hb2185", "report", { homes_per_lot: 3 });
  assert.ok(c.yours);
  assert.match(text(docHtml(d, CSS)), /public budget figures are for the official settings only/);
});

// ---------------------------------------------------------------- D-361: range label, sign, biases, cautions

test("fiscal ranges are labelled ranges under the stated assumptions, never 80% ranges, on the panel and in the documents", () => {
  const panel = readFileSync(join(ROOT, "app/src/components/FiscalPanel.tsx"), "utf8");
  for (const line of panel.split("\n").filter((l) => /<caption>|<summary>/.test(l))) assert.doesNotMatch(line, /80% range/, line.trim().slice(0, 80));
  assert.match(FISCAL_TEXT.range, /range under the stated assumptions/);
  for (const geo of [{ kind: "state", id: null }, { kind: "county", id: "42003" }] as Geo[]) for (const kind of ["report", "paper"] as DocKind[]) {
    const { d } = doc(geo, "hb2185", kind);
    const caps = d.blocks.filter((b) => b.b === "table" && b.name.startsWith("public-budgets")).map((b) => segsText((b as { caption: Seg[] }).caption));
    assert.ok(caps.length > 0);
    for (const c of caps) { assert.doesNotMatch(c, /80% range/, c); }
    assert.ok(caps.some((c) => /range under the stated assumptions/.test(c)), `${kind} ${geo.kind}`);
  }
});

test("the sign table: each local net in both stored readings, and the flip named where the stored ranges show it", () => {
  const b = parseFiscal(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/fiscal.json"), "utf8")));
  const v = fiscalView(b, "hb2185", { kind: "state", id: null }, "Pennsylvania") as FiscalView;
  const rows = signRows(v);
  assert.deepEqual(rows.map((r) => r.level), ["county", "municipality", "school_district"]);
  for (const r of rows) {
    const d = (r.def as { fig: FCite }).fig.q, g = (r.gross as { fig: FCite }).fig.q;
    assert.equal(r.flips, (d[0] > 0 && g[2] < 0) || (d[2] < 0 && g[0] > 0));
  }
  // stored values: the county net is wholly positive in the default reading and wholly negative in the gross reading
  const county = rows.find((r) => r.level === "county")!;
  assert.equal(county.defSign, "positive"); assert.equal(county.grossSign, "negative"); assert.ok(county.flips);
  // D-406: on HB 2185's 602(d) reading the municipal net's default range crosses zero, so only the county flips outright
  assert.match(signSentence(rows), /sign changes with the share for county government:/);
  assert.match(signSentence(rows), /For municipalities, the net's range crosses zero in the default reading/);
  // current law counts every home in full: no sign table, and a sentence that says why
  const cur = fiscalView(b, "current", { kind: "state", id: null }, "Pennsylvania") as FiscalView;
  assert.deepEqual(signRows(cur), []);
  assert.match(signSentence([]), /current-law homes are counted in full/);
  for (const kind of ["report", "paper"] as DocKind[]) assert.ok(doc({ kind: "state", id: null }, "hb2185", kind).d.blocks.some((x) => x.b === "table" && x.name === "public-budgets-sign"), kind);
});

test("the bias list names the items in the policy's favour, the items against it, and says no overall direction can be stated", () => {
  assert.ok(FISCAL_TEXT.biasesHigh.length >= 4 && FISCAL_TEXT.biasesLow.length >= 4);
  const high = FISCAL_TEXT.biasesHigh.join(" ");
  for (const w of [/Capital costs left out/, /State costs left out/, /wholly new/, /One share for every level/]) assert.match(high, w);
  assert.match(FISCAL_TEXT.biasesOverall, /none can be stated/);
  const t = text(docHtml(doc({ kind: "state", id: null }, "hb2185", "report").d, CSS));
  assert.match(t, /in the policy's favour/); assert.match(t, /Overall direction: none can be stated/);
});

test("missing-middle scenarios carry the likely-high caveat into the dollars; the valuation note and the school sign under market value", () => {
  const b = parseFiscal(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/fiscal.json"), "utf8")));
  assert.ok(isMiddle(b, "hb2185") && isMiddle(b, "missing_middle_benchmark"));
  assert.ok(!isMiddle(b, "hb2186") && !isMiddle(b, "current_law"));
  assert.match(text(docHtml(doc({ kind: "county", id: "42003" }, "hb2185", "report").d, CSS)), /Missing-middle home counts likely run high/);
  assert.doesNotMatch(text(docHtml(doc({ kind: "county", id: "42003" }, "hb2186", "report").d, CSS)), /Missing-middle home counts likely run high/);
  assert.match(FISCAL_TEXT.valuation, /opposite of the supply model's own condition/);
  const v = fiscalView(b, "hb2185", { kind: "state", id: null }, "Pennsylvania") as FiscalView;
  const mv = marketValueSchool(b, v)!;
  assert.ok(mv.revenue.q[1] > mv.costs.q[1] && mv.net.q[1] < 0 && mv.changes, "stored: the school net's sign changes with the valuation");
  assert.match(text(docHtml(doc({ kind: "state", id: null }, "hb2185", "report").d, CSS)), /school net's sign changes with the valuation basis/);
  // the stored cautions say the same, so the paper's "Cautions as stored" carries them
  assert.ok(b.cautions.some((x) => /range under the stated assumptions/.test(x)));
  assert.ok(b.cautions.some((x) => /opposite of the supply model's own condition/.test(x)));
  assert.ok(b.cautions.some((x) => /Missing-middle scenarios/.test(x)));
  assert.ok(b.cautions.some((x) => /no overall direction can be stated/.test(x)));
});
