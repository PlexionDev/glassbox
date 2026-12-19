import test from "node:test";
import assert from "node:assert/strict";
import { slideRunId, type Slide } from "../../app/lib/presenter.ts";
import type { AnswersFile } from "../../app/lib/answers.ts";
import { coverageLabel, coverageText, menuName, paOnlyNote, type Coverage, type DataGrade } from "../../app/lib/coverage.ts";
import { hasComparablePanel, afterLawWords, type DataValueRow } from "../../app/lib/dataValue.ts";
import { readingStatus } from "../../app/lib/readingStatus.ts";

// Test identifiers deliberately differ from production IDs. The UI must resolve
// the selected choice through the published run map, never a position or literal.
test("A slide keeps its own citation after reordering, filtering or moving to another state", () => {
  const choices = [{ id: "first", run: "bill_a" }, { id: "second", run: "bill_b" }];
  const records = {
    choices, runs: { bill_a: { run_id: "runA" }, bill_b: { run_id: "runB" } },
  } as unknown as AnswersFile;
  const slide = { kind: "result", id: "second" } as Slide;
  assert.equal(slideRunId(records, slide), "runB");
  assert.equal(slideRunId({ ...records, choices: [...records.choices].reverse() }, slide), "runB");
  assert.equal(slideRunId({ ...records, choices: records.choices.slice(1) }, slide), "runB");
  const other = { ...records, runs: { bill_b: { ...records.runs.bill_b!, run_id: "elsewhere" } } };
  assert.equal(slideRunId(other, slide), "elsewhere");
  assert.equal(slideRunId({ ...records, runs: {} }, slide), null);
  assert.equal(slideRunId({ ...records, choices: [] }, slide), null);
  assert.equal(slideRunId(records, { kind: "close", title: "", lines: [] }), null);
  assert.equal(slideRunId(records, { kind: "title", title: "", subtitle: "", member: null, note: "" }), null);
});

test("Incomplete scenario sets are explicit even when the state's publication code is complete", () => {
  const rail = "Not available yet: rail stop data missing";
  const coverage: Coverage = {
    label: "Complete", level: "complete", chambers: ["house", "senate"], districts_note: null,
    scenarios: { with_figures: ["adu", "middle", "parking", "fees"], missing: [{ id: "tod", reason: rail }] },
    missing: [],
  };
  assert.equal(coverageLabel(coverage), "4 of 5 benchmarks");
  assert.match(coverageText(coverage), /rail stop data missing/);
  assert.doesNotMatch(menuName({ name: "Example", coverage }), /complete/i);
  assert.equal(coverage.level, "complete");
  const full = { ...coverage, scenarios: { with_figures: [...coverage.scenarios.with_figures, "tod"], missing: [] } };
  assert.equal(coverageLabel(full), "5 of 5 benchmarks");
  const withReason = { ...coverage, missing: [`Transit-oriented benchmark: no figure (${rail}).`] };
  assert.equal(coverageText(withReason).split(rail).length, 2);
});

test("Annual history may be held while a state's town permit inputs are in use", () => {
  const grade: DataGrade = { grade: "B", missing: 2, layers: [
    { id: "history", label: "Annual records", counted: true, status: "held", detail: "" },
    { id: "towns", label: "Town records", counted: true, status: "yes", detail: "" },
  ] };
  const sentence = paOnlyNote("Example", grade);
  assert.match(sentence, /Permit history by year is not used for Example/);
  assert.doesNotMatch(sentence, /town/i);
  assert.doesNotMatch(sentence, /five benchmarks/);
});

test("A component panel cannot authorize a bill-wide percentage, cost or leading recommendation", () => {
  for (const panel_basis of ["detached only", "exemptions omitted", undefined]) {
    const row = { panel_basis, best: { share: 0.3 }, after_law: [{ name: "Uptake", share: 0.5 }] } as DataValueRow;
    assert.equal(hasComparablePanel(row), false);
    assert.equal(afterLawWords(row), null);
    assert.equal(row.best?.share, 0.3);
    assert.equal(hasComparablePanel({ ...row, panel_basis: null }), true);
  }
});

test("A failed session check stays distinct from a dated, successful search with zero results", () => {
  const evening = new Date("2026-12-20T01:00:00Z"); // 19 December, Eastern
  assert.equal(readingStatus("read", "2026-12-18", evening).kind, "dated");
  assert.match(readingStatus("read", "2026-12-12", evening).note, /7 days ago/);
  assert.equal(readingStatus("checked by hand", "2026-12-12", evening).kind, "unavailable");
  for (const invalid of [null, "2026-02-31", "2026-12-22", "unknown"]) {
    assert.equal(readingStatus("read", invalid, evening).kind, "undated");
  }
});
