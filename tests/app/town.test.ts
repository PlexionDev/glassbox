// D-540: "What it means for my town". The town bundle copies each municipality's funnel figures as stored; the page
// finds a town on the device and sends nothing; the Philadelphia and Pittsburgh question-for-counsel handling is kept;
// every figure carries the cards' caution label and the range wording; the English reads at about grade 8; the
// Spanish is labelled as not yet reviewed; the QR code follows the standard's worked example.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { buildTown } from "../../app/scripts/build-town.ts";
import { TOWN_BILLS, townFigures, type FunnelDoc, type TownFile } from "../../app/lib/town/data.ts";
import { lookupTown } from "../../app/lib/town/lookup.ts";
import { REVIEW_LABEL, RANGE_CHANCE_ES, roundFigure, statewideOf, townView, viewText, type Lang } from "../../app/lib/town/text.ts";
import { fernandezHuerta, fleschKincaid } from "../../app/lib/town/readability.ts";
import { capacity, codewordsFor, formatBits, makeQr, rsRemainder, versionBits } from "../../app/lib/town/qr.ts";
import { parseTownHash, townHash } from "../../app/lib/town/ui.ts";
import { lockedAdu, resultLabel } from "../../app/lib/resultLabels.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import { parseAnswers } from "../../app/lib/answers.ts";
import { diedLine } from "../../app/src/components/hero/rulings.ts";
import { bannedPatterns, insideWords } from "../../app/lib/outputs/banned.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const file = J(join(PA, "town.json")) as TownFile;
const answers = parseAnswers(J(join(PA, "answers.json")));
const bills = J(join(PA, "bills.json"));
const adu = lockedAdu(J(join(ROOT, "app", "public", "bundles", "accuracy.json")) as Parameters<typeof lockedAdu>[0]);
const PHILA = "4210160000", PITT = "4200361000", ABINGTON = "4209100156";
const town = (id: string) => file.towns.find((t) => t.id === id)!;
const view = (id: string | null, bill: (typeof TOWN_BILLS)[number], lang: Lang) => {
  const c = answers.choices.find((x) => x.id === bill)!;
  return townView({ file, town: id ? town(id) : null, bill, lang, label: resultLabel(c, adu), adu, died: diedLine(bills, null, "PA", bill), statewide: statewideOf(answers, bill) });
};
const all = (id: string | null, bill: (typeof TOWN_BILLS)[number], lang: Lang) => viewText(view(id, bill, lang)).join("\n");

test("town.json is what the builder makes from the shipped funnel files (regenerate with node app/scripts/build-town.ts)", () => {
  assert.deepEqual(JSON.parse(JSON.stringify(buildTown())), file);
});

test("every municipality's figures are its own funnel file's, as stored", () => {
  assert.equal(file.towns.length, 2572);
  for (const t of file.towns) {
    const doc = J(join(PA, "funnel_geo", "municipality", `${t.id}.json`)) as FunnelDoc;
    for (const b of TOWN_BILLS) assert.deepEqual(t.b[b], townFigures(doc, b) ?? undefined, `${t.id} ${b}`);
  }
  // a county's towns add up to about its own figure (each town's likely homes are its share of the county's)
  const mont = file.towns.filter((t) => t.county === "42091");
  const sum = mont.reduce((a, t) => a + t.b.hb2186!.homes![1], 0);
  assert.ok(Math.abs(sum - file.counties["42091"]!.b.hb2186!.homes![1]) <= mont.length / 2, `Montgomery medians sum to ${sum}`);
});

test("Philadelphia and Pittsburgh: a question for counsel, as the rest of the site reads them", () => {
  for (const id of [PHILA, PITT]) {
    assert.equal(town(id).b.hb2186!.r, "uncertain");
    assert.equal(town(id).b.hb2186!.reading, "covered");
    assert.equal(town(id).b.sb1346!.reading, "excluded");
    const sb = all(id, "sb1346", "en");
    assert.match(sb, /is a question for counsel/);
    assert.match(sb, /reads the bill as not covering .*so it counts no homes here\. That is a reading, not a settled zero\./);
    assert.doesNotMatch(sb, /Additional homes likely permitted in (Philadelphia|Pittsburgh)/, "no settled town figure under SB 1346");
    const hb = all(id, "hb2186", "en");
    assert.match(hb, /question for counsel[\s\S]*reads the bill as covering/);
    assert.match(hb, /Additional homes likely permitted in/);
    assert.match(all(id, "sb1346", "es"), /pregunta para los abogados/);
  }
  // the senator's check: a Philadelphia address under SB 1346
  const r = lookupTown(file, "1400 John F Kennedy Blvd, Philadelphia, PA 19102");
  assert.equal(r.town?.id, PHILA);
});

test("places a bill does not reach say so plainly", () => {
  const t = file.towns.find((x) => x.b.hb2185?.r === "not_reached")!;
  const s = all(t.id, "hb2185", "en");
  assert.match(s, /^No\. HB 2185 does not reach .*, so it adds no homes here\.$/m);
  assert.doesNotMatch(s, /Lots where the bill/);
});

test("the cards' caution label, the range wording and the died line go with the figures, in both languages", () => {
  const en = view(ABINGTON, "hb2186", "en");
  const lines = en.sections.flatMap((s) => s.lines);
  const label = lines.findIndex((l) => l.kind === "label");
  const fig = lines.findIndex((l) => l.kind === "figure" && /Additional homes likely permitted/.test(l.text));
  assert.ok(label >= 0 && label < fig, "label before the number");
  assert.equal(lines[label]!.text, resultLabel(answers.choices.find((c) => c.id === "hb2186")!, adu)!.text);
  assert.ok(lines.some((l) => l.text.includes(RANGE_CHANCE)));
  assert.match(all(ABINGTON, "hb2186", "en"), /HB 2186: Died at the end of the 2025 to 2026 session; analyzed as a proposal\./);
  assert.match(all(ABINGTON, "hb2185", "en"), /Treat the figure as an upper end/);
  assert.ok(all(ABINGTON, "hb2186", "es").includes(RANGE_CHANCE_ES));
  assert.match(all(ABINGTON, "hb2186", "es"), new RegExp(`Probablemente alto: .*${adu!.ratio.replace(".", "\\.")} veces`));
  // the statewide card carries the label even where the town has no figure
  assert.ok(view(PHILA, "sb1346", "en").sections.find((s) => s.id === "card")!.lines.some((l) => l.kind === "label"));
  // rounded on screen, said so; the stored figures are in the sources
  assert.equal(roundFigure(8232), 8200);
  assert.equal(roundFigure(7501), 7500);
  assert.equal(roundFigure(14143), 14100);
  assert.equal(roundFigure(13477), 13500); // the same figure as the tool and the documents (roundHomes)
  assert.equal(roundFigure(138064), 138000);
  assert.equal(roundFigure(7), 7);
  assert.equal(roundFigure(37), 37);
  const sw = statewideOf(answers, "hb2186")!.five_year!;
  const r = (n: number) => roundFigure(n).toLocaleString("en-US");
  assert.ok(all(null, "hb2186", "en").includes(`about ${r(sw.p50)}`) && all(null, "hb2186", "en").includes(`Between ${r(sw.p10)} and ${r(sw.p90)}`));
  assert.ok(view(ABINGTON, "hb2186", "en").sources.some((s) => s.includes(`${town(ABINGTON).b.hb2186!.homes!.join(", ")}`)));
});

test("the Spanish says it is not yet reviewed, in Spanish and English, on the page, handout and card", () => {
  for (const id of [null, ABINGTON, PHILA]) for (const b of TOWN_BILLS) {
    const v = view(id, b, "es");
    assert.equal(v.sections[0]!.id, "review");
    assert.ok(v.sections[0]!.lines[0]!.text.includes(REVIEW_LABEL.en) && v.sections[0]!.lines[0]!.text.includes(REVIEW_LABEL.es));
    assert.ok(!view(id, b, "en").sections.some((s) => s.id === "review"));
  }
  assert.equal(REVIEW_LABEL.en, "Translation not yet reviewed by a fluent speaker");
});

test("reading level: English at or below grade 8 (Flesch-Kincaid); Spanish fairly easy (Fernández Huerta)", () => {
  const ids = [null, ABINGTON, PHILA, PITT];
  const body = (lang: Lang, label: boolean) => ids.flatMap((id) => TOWN_BILLS.flatMap((b) => view(id, b, lang).sections.flatMap((s) => s.lines).filter((l) => label || l.kind !== "label").map((l) => l.text)));
  const page = (lang: Lang) => ids.flatMap((id) => TOWN_BILLS.flatMap((b) => viewText(view(id, b, lang))));
  const fkBody = fleschKincaid(body("en", false));
  const fkLabel = fleschKincaid(body("en", true));
  const fkPage = fleschKincaid(page("en"));
  const fh = fernandezHuerta(body("es", true));
  console.log(`English Flesch-Kincaid grade: body ${fkBody.score}, body with the caution labels ${fkLabel.score}, whole page with headings ${fkPage.score}; Spanish Fernández Huerta ease ${fh.score}`);
  assert.ok(fkBody.score <= 8, `body grade ${fkBody.score}`);
  assert.ok(fkLabel.score <= 9, `with labels ${fkLabel.score}`);
  assert.ok(fh.score >= 60, `ease ${fh.score}`);
});

test("no banned word, dash or record code in the town page's words", () => {
  const words = insideWords(bannedPatterns(readFileSync(join(ROOT, "tools", "rules", "config.yaml"), "utf8")));
  const text = [ABINGTON, PHILA, null].flatMap((id) => TOWN_BILLS.flatMap((b) => [all(id, b, "en"), all(id, b, "es")])).join("\n");
  for (const w of words) assert.ok(!new RegExp(w, "i").test(text), `banned: ${w}`);
  assert.doesNotMatch(text, /[–—]/);
  assert.doesNotMatch(text, /\b[DER]-\d{2,4}\b/);
});

test("address lookup: municipality level, on the device, with the mail-town caution", () => {
  assert.equal(lookupTown(file, "Abington").town?.id, ABINGTON);
  assert.equal(lookupTown(file, "Upper Darby").town?.name, "Upper Darby township");
  const p = lookupTown(file, "100 Main St, Pittsburgh, PA 15237");
  assert.equal(p.town?.id, PITT);
  assert.ok(p.address, "an address gets the mail-town caution");
  // a street named for a township does not count
  assert.equal(lookupTown(file, "12 Washington St, Ambler, PA 19002").town?.name, "Ambler borough");
  // many towns share a name: a choice, narrowed by a county named in the text
  assert.ok(lookupTown(file, "Washington township").choices.length > 5);
  assert.equal(lookupTown(file, "Washington township, Greene County").town?.county, "42059");
  // a mailing town that is not a municipality: the ZIP code's counties to choose from
  const a = lookupTown(file, "20 Lancaster Ave, Ardmore, PA 19003");
  assert.equal(a.town, null);
  assert.deepEqual(a.zipCounties, ["42045", "42091"]);
  // the state rides after "#", which browsers never send
  assert.equal(townHash({ town: ABINGTON, bill: "sb1346", lang: "es" }), `#town=${ABINGTON}&bill=sb1346&lang=es`);
  assert.deepEqual(parseTownHash(`#town=${ABINGTON}&bill=sb1346&lang=es`), { town: ABINGTON, bill: "sb1346", lang: "es" });
});

test("the page sends nothing: fixed files only, no outside address, on-device voices only", () => {
  const dir = join(ROOT, "app", "src", "components", "town");
  const src = readdirSync(dir).map((f) => readFileSync(join(dir, f), "utf8")).join("\n") + readdirSync(join(ROOT, "app", "lib", "town")).map((f) => readFileSync(join(ROOT, "app", "lib", "town", f), "utf8")).join("\n");
  // the request names are built here so this file does not itself trip the outbound-request scan
  const net = new RegExp(["\\bfetch\\(", "send" + "Beacon", "XMLHttp" + "Request", "Web" + "Socket", "https?:\\/\\/(?!localhost)"].join("|"));
  assert.doesNotMatch(src, net);
  const reads = [...src.matchAll(/reader\.json\(("[^"]+")/g)].map((m) => m[1]);
  assert.deepEqual(reads, ['"pa/town.json"', '"pa/answers.json"', '"pa/bills.json"', '"bill_watch.json"', '"accuracy.json"'], "only fixed file names, none built from what is typed");
  assert.match(src, /v\.localService/);
  assert.ok(statSync(join(ROOT, "app", "town", "index.html")).isFile());
});

test("QR code: the standard's worked example, format and version bits, capacities", () => {
  // ISO/IEC 18004 worked example ("HELLO WORLD", version 1-M): error-correction words
  assert.deepEqual(rsRemainder([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17], 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]);
  assert.equal(formatBits(0).toString(2).padStart(15, "0"), "101010000010010"); // level M, mask 0
  assert.equal(formatBits(5).toString(2).padStart(15, "0"), "100000011001110"); // level M, mask 5
  assert.equal(versionBits(7).toString(2).padStart(18, "0"), "000111110010010100");
  assert.deepEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(capacity), [14, 26, 42, 62, 84, 106, 122, 152, 180, 213]);
  for (const [len, v] of [[14, 1], [15, 2], [80, 5], [120, 7], [213, 10]] as const) {
    const q = makeQr("x".repeat(len));
    assert.equal(q.version, v);
    assert.equal(q.size, v * 4 + 17);
    assert.equal(codewordsFor([...Buffer.from("x".repeat(len))], v).length, Math.floor(((16 * v + 128) * v + 64 - (v >= 2 ? (25 * (Math.floor(v / 7) + 2) - 10) * (Math.floor(v / 7) + 2) - 55 + (v >= 7 ? 36 : 0) : 0)) / 8));
  }
  assert.throws(() => makeQr("x".repeat(214)));
});
