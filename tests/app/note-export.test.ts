/** Generated files only. No network, real people, credentials or production bundles. */
import { test } from "node:test";
import { strict as assert } from "node:assert";
import { crc32 } from "node:zlib";
import { buildNote, noteText, noteHtml, NET_MEDIAN_NOTE, type NoteInput } from "../../app/lib/fiscalNote.ts";
import { noteDocx, NOTE_DOCX_TYPE } from "../../app/lib/noteDocx.ts";

function parts(file: ArrayBuffer): Map<string, string> {
  const b = Buffer.from(file);
  const out = new Map<string, string>();
  // Walk the central directory independently of the writer. Check offsets,
  // lengths and each stored payload with the Node CRC implementation.
  const end = b.length - 22;
  assert.equal(b.readUInt32LE(end), 0x06054b50);
  let cursor = b.readUInt32LE(end + 16);
  for (let i = 0; i < b.readUInt16LE(end + 10); i++) {
    assert.equal(b.readUInt32LE(cursor), 0x02014b50);
    const local = b.readUInt32LE(cursor + 42);
    assert.equal(b.readUInt32LE(local), 0x04034b50);
    assert.equal(b.readUInt16LE(local + 8), 0);
    const length = b.readUInt32LE(cursor + 24);
    const nameLen = b.readUInt16LE(cursor + 28);
    const name = b.toString("utf8", cursor + 46, cursor + 46 + nameLen);
    const offset = local + 30 + b.readUInt16LE(local + 26) + b.readUInt16LE(local + 28);
    const value = b.subarray(offset, offset + length);
    assert.equal(crc32(value), b.readUInt32LE(cursor + 16));
    assert.equal(crc32(value), b.readUInt32LE(local + 14));
    out.set(name, value.toString("utf8"));
    cursor += 46 + nameLen + b.readUInt16LE(cursor + 30) + b.readUInt16LE(cursor + 32);
  }
  assert.equal(cursor, end);
  return out;
}

const input: NoteInput = {
  bill: { policy: "demo", number: "HB 1", chamber: "House", printers_number: 1, sponsor: "Example",
    title: "Land & housing <example>", outcome: "analyzed as a proposal", status_as_of: "2026-12-01",
    page: "https://www.palegis.us/example", clauses: { total: 2, modelled: [], flagged: ["Review reach."], not_modelled: ["Review fees."] } },
  homes: { measure: "Units authorized", label: "Likely high", q: [1, 3, 5], scenario: false },
  run: { run_id: "test-id", command: "sample && sample", model_code_sha256: "test", data_date: "2026-12-01" },
  years: [2027, 2028, 2029, 2030, 2031], cautions: [], fiscal: { ok: false, why: "no published fiscal figures" },
};

test("statewide DOCX is a deterministic Office package with traceable text, source links and a page field", () => {
  const d = buildNote(input);
  const file = noteDocx(d);
  assert.deepEqual(file, noteDocx(d));
  const docs = parts(file);
  assert.ok(docs.get("[Content_Types].xml")!.includes(NOTE_DOCX_TYPE + ".main+xml"));
  assert.ok(docs.get("_rels/.rels")!.includes('Target="word/document.xml"'));
  assert.ok(docs.get("word/footer1.xml")!.includes('w:instr="PAGE"'));
  assert.ok(docs.get("word/_rels/document.xml.rels")!.includes("geo=state&amp;policy=demo&amp;economy=typical"));
  const content = docs.get("word/document.xml")!;
  assert.match(content, /Land &amp; housing &lt;example&gt;/);
  assert.match(content, /sample &amp;&amp; sample/);
  for (const body of [content, noteText(d), noteHtml(d)]) {
    for (const value of ["2027 to 2031", "Likely high", "between 1 and 5", "test-id", "no published fiscal figures"]) assert.ok(body.includes(value), value);
    assert.ok(body.indexOf("Likely high") < body.indexOf("between 1 and 5"));
    assert.ok(!body.includes(NET_MEDIAN_NOTE));
  }
  assert.ok(!content.includes("<w:tbl>"));
  assert.match(content, /Review reach\./);
  assert.match(content, /Review fees\./);
});

test("annual and alternative fiscal readings remain separate editable tables", () => {
  const d = buildNote(input);
  d.table = { caption: "Annual", cols: ["Level", "Revenue", "Cost", "Net"], rows: [["County", "$10", "$5", "$5"]] };
  d.sensitivity = { caption: "Sensitivity", cols: ["Level", "Default", "All"], rows: [["County", "$5", "minus $3"]] };
  d.billPage = "file:///not-a-source";
  const docs = parts(noteDocx(d));
  const body = docs.get("word/document.xml")!;
  assert.equal(body.match(/<w:tbl>/g)?.length, 2);
  assert.equal(body.match(/<w:tblHeader\/>/g)?.length, 2);
  assert.doesNotMatch(docs.get("word/_rels/document.xml.rels")!, /file:/);
  for (const format of [body, noteText(d), noteHtml(d)]) {
    assert.ok(format.indexOf("Likely high") < format.indexOf("$10"));
    assert.ok(format.indexOf("$10") < format.indexOf(NET_MEDIAN_NOTE));
    assert.ok(format.indexOf(NET_MEDIAN_NOTE) < format.indexOf("Sensitivity"));
    assert.equal(format.split(NET_MEDIAN_NOTE).length, 2);
    assert.match(format, /minus \$3/);
    assert.match(format, /capital costs/);
  }
});

test("HB 2186 keeps the flagged reading and asks about the shared bathroom assumption only for that bill", () => {
  const line = "Attached, within the house, or detached on the same lot.";
  const bill = { ...input.bill, number: "HB 2186", policy: "hb2186", clauses: { ...input.bill.clauses, flagged: [line] } };
  const d = buildNote({ ...input, bill });
  for (const format of [parts(noteDocx(d)).get("word/document.xml")!, noteText(d), noteHtml(d)]) {
    assert.ok(format.includes(line));
    assert.match(format, /shares a bathroom.*independent living facilities\?/);
  }
  assert.deepEqual(bill.clauses.flagged, [line]);
  assert.deepEqual(buildNote({ ...input, bill: { ...bill, number: "SB 1346", policy: "sb1346" } }).counsel, [line]);
});
