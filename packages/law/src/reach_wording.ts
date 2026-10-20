/**
 * Reach wording guard (Paul, 2026-10-18; L7, D-197): generated text must describe each statute's reach the way the
 * snapshot's reach records do.
 *
 * What:   subjects(snap) builds, per amended statute in data/reach_wording.json, the names that refer to it (the
 *         statute or the bills that amend it) and, from the snapshot's reach rows, the places and classes it does
 *         not reach (covered "n" or "uncertain") and those it does (covered "y").
 *         wordingErrors(text, subjects, fallback) splits the text into sentences. Each reach verb ("extends",
 *         "covers", "reaches", "applies to", "governs", "includes") is tied to the statute named closest before it
 *         in the sentence, or to the text's own subject (fallback: the brief's bill, "the bill"). It fails when
 *           - a verb with no negation just before it ("does not cover") is followed in the sentence by a place or
 *             class that statute does not reach ("MPC ... extends to Philadelphia", "covers first-class cities");
 *           - an exclusion phrase ("excludes", "leaves out", "does not reach") tied to a statute is followed by a
 *             place or class that statute does reach ("HB 2186 ... excludes Pittsburgh");
 *           - a place or class the statute does not reach is named with no exclusion word in the few words before it
 *             ("the estimate is likely low ... most in Philadelphia", in a text about SB 1346);
 *           - a place or class whose reach record is uncertain (D-201: the text leaves it open and the model runs a
 *             project reading) is said to be reached or not reached with no hedge in the sentence ("reading",
 *             "uncertain", "question for counsel", "whether", "not a court decision" or the decision's D-number).
 *         An uncertain row counts as its modeled reading for the rules above, so a sentence that contradicts the
 *         reading the model runs still fails, hedged or not.
 *         The object of a verb runs to the next clause break (';', ':', ', which', ', where', ', so'), the next verb or
 *         the next statute named; table cells, list items and paragraphs are separate sentences.
 * Why:    One wrong sentence ("an MPC amendment extends to Philadelphia") contradicts the reach check it summarises.
 *         The rules are state-independent; a state plugs in through its reach rows and its names in the data file.
 */

import { readFileSync } from "node:fs";

const CONFIG = JSON.parse(readFileSync(new URL("../data/reach_wording.json", import.meta.url), "utf8"));

export interface Subject { id: string; state: string; names: RegExp; notReached: { label: string; rx: RegExp }[]; reached: { label: string; rx: RegExp }[];
  uncertain: { label: string; rx: RegExp; decision: string }[]; requiredCaveat?: string }
type Snap = { jurisdiction: { abbr: string }; records: Record<string, any[]> };

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const ORD = /\b(first|second|third|fourth|fifth|sixth|seventh|eighth)\b/;

/** Ways a class is written: its own label, and for a numbered class the statute does not reach ("city of the first
 *  class") the short forms ("first-class city", "first and second class") without matching a lettered class ("second
 *  class A"). A class the statute reaches matches only its own label. */
function classPatterns(cls: string, short: boolean): RegExp {
  const parts = [`\\b${esc(cls)}\\b${/class$/.test(cls) ? "(?! A\\b)" : ""}`];
  // D-228: a class named in the plural ("home rule municipalities") is the same class.
  if (/y$/.test(cls)) parts.push(`\\b${esc(cls.slice(0, -1))}ies\\b`);
  const m = ORD.exec(cls);
  if (short && m && /class$/.test(cls)) {
    const o = m[1]!;
    const num = { first: "1st", second: "2nd", third: "3rd", fourth: "4th", fifth: "5th", sixth: "6th", seventh: "7th", eighth: "8th" }[o];
    parts.push(`\\b${num}[- ]class\\b(?! A\\b)`, `\\b${o}[- ]class\\b(?! A\\b)`, `\\b${o}-? and \\w+[- ]class(?:es)?\\b(?! A\\b)`, `\\b\\w+ and ${o} class(?:es)?\\b(?! A\\b)`);
  }
  return new RegExp(parts.join("|"), "i");
}

/** Names of the places and classes of some reach rows: examples (proper names) and class labels specific enough to
 *  name a class in running text (three words or more, or a numbered class); a one- or two-word class ("county",
 *  "town") is too common a word to check. */
function names(rows: any[], short: boolean): { label: string; rx: RegExp }[] {
  return rows.flatMap((r) => [...(r.examples ?? []).map((e: string) => ({ label: e, rx: new RegExp(`\\b${esc(e)}\\b`) })),
    ...(r.local_government_class.split(/\s+/).length >= 3 || ORD.test(r.local_government_class) ? [{ label: r.local_government_class, rx: classPatterns(r.local_government_class, short) }] : [])]);
}

/** The statutes of one snapshot, with what each reaches (data/reach_wording.json; rows from the snapshot). */
export function subjects(snap: Snap): Subject[] {
  const st = snap.jurisdiction.abbr;
  const conf = (CONFIG.states[st] ?? []) as { id: string; reach_statutes: string[]; names: string; required_caveat?: string }[];
  const reach = snap.records["reach"] ?? [];
  return conf.map((c) => {
    // A bill's own rows replace the base statute's rows class by class (as the reach check reads them).
    const byClass = new Map<string, any>();
    for (const s of c.reach_statutes) for (const r of reach.filter((x) => x.statute === s)) byClass.set(r.local_government_class, r);
    const rows = [...byClass.values()];
    if (!rows.length) throw new Error(`${st} ${c.id}: no reach rows for ${c.reach_statutes.join(", ")}`);
    const eff = (r: any) => (r.covered === "uncertain" ? r.modeled_reading : r.covered);
    const unc = rows.filter((r) => r.covered === "uncertain");
    return { id: c.id, state: st, names: new RegExp(c.names, "g"), notReached: names(rows.filter((r) => eff(r) !== "y"), true), reached: names(rows.filter((r) => eff(r) === "y"), false),
      uncertain: unc.flatMap((r) => names([r], eff(r) !== "y").map((n) => ({ ...n, decision: String(r.decision ?? "") }))), ...(c.required_caveat ? { requiredCaveat: c.required_caveat } : {}) };
  });
}

const REACH_VERB = /\b(extends?|extending|extended|covers?|covering|covered|reach(?:es)?|reaching|applies (?:to|in)|apply (?:to|in)|governs?|includes?)\b/gi;
const EXCLUDE = /\b(excludes?|excluded|excluding|omits?|omitted|leaves? out|left out|leaves?(?= [^,;.]{1,60} outside)|leaves?(?= [^,;.]{1,60} out\b)|does not (?:reach|govern|cover|apply (?:to|in))|do not (?:reach|govern|cover|apply (?:to|in))|(?:was|is|has been) (?:not|never) applied (?:to|in)|not reached|outside)\b/gi;
const NEGATION = /\b(not|no|never|neither|nor|without)\b|n't\b/i;
// A clause that excludes, or that asks (a home-rule question for counsel is a question, not a statement of reach).
const EXCLUDED_NEAR = /\b(not|no|never|neither|nor|without|excludes?|excluded|excluding|leaves? out|left out|outside|other than|except|drops? out|dropped|whether|question)\b|n't\b/i;
const BREAK = /[;:]|, (?:which|where|so|but)\b/;
// Words that mark a statement about an uncertain reach as a reading, not a settled fact (D-201).
// Specific phrases only (D-201 review): "reading" alone or any D-number is not a hedge; the row's own decision is.
const HEDGE = /\bproject reading\b|\bnot a court decision\b|\bquestion for counsel\b|\bfor counsel\b|\bwhether\b[^.;]{0,80}\b(?:reach|govern|charter|cover|appl)|\buncertain\b|\b(?:Title 53|standard|MPC|Planning Code) reading\b/i;
/** A place named before a passive reach phrase ("Philadelphia is not governed by the MPC", "falls outside SB 1346"). */
const PASSIVE = /\b(?:are|is)(?: not)? (?:governed|covered|reached) by\b|\b(?:falls?|lies?) outside\b|\b(?:are|is) outside\b|\b(?:are|is) not subject to\b|\b(?:are|is) (?:excluded|left out)\b/gi;

/** Sentences of a text: block elements (cells, list items, paragraphs, headings) and line breaks end a sentence. */
export function sentences(text: string): string[] {
  return text.replace(/<head>[\s\S]*?<\/head>/i, " ").replace(/<\/?(?:td|th|tr|li|p|h\d|div|section|table|thead|tbody|ul|ol|br|title)\b[^>]*>/gi, "\n")
    .replace(/<[^>]+>/g, " ").replace(/&nbsp;|&#160;/g, " ").replace(/&quot;/g, '"').replace(/&amp;/g, "&")
    .split(/\n+/).flatMap((block) => block.replace(/\s+/g, " ").split(/(?<=[.!?])\s+(?=[A-Z"(])/)).map((s) => s.trim()).filter(Boolean);
}

/** Errors in one text. `fallback`: the subject id of sentences that name no statute (the bill a brief is about), or
 *  null when such sentences are not checked. */
export function wordingErrors(text: string, subs: Subject[], fallback: string | null, where = "text"): string[] {
  const errs: string[] = [];
  for (const raw of sentences(text)) {
    const s = raw;
    // Where a statute's excluded names are looked for, the names of what it reaches are masked first, so a shorter
    // name cannot match inside a longer one ("second class" inside "township of the first or second class").
    const masked = (sub: Subject, t: string) => sub.reached.reduce((x, r) => x.replace(new RegExp(r.rx.source, "gi"), (m) => "\u2063".repeat(m.length)), t);
    const mentions = subs.flatMap((sub) => [...s.matchAll(sub.names)].map((m) => ({ sub, at: m.index! })));
    // The statute named closest before; else the text's own subject; else the statute named later in the sentence.
    const subjectAt = (i: number) => mentions.filter((m) => m.at < i).sort((a, b) => b.at - a.at)[0]?.sub ?? subs.find((x) => x.id === fallback)
      ?? mentions.filter((m) => m.at > i).sort((a, b) => a.at - b.at)[0]?.sub;
    const verbs = [...s.matchAll(REACH_VERB), ...s.matchAll(EXCLUDE)].map((m) => m.index!);
    // The verb's object: up to the next clause break, verb or statute named.
    const object = (at: number, len: number) => {
      const rest = s.slice(at + len);
      const ends = [rest.search(BREAK), ...verbs.filter((i) => i > at + len).map((i) => i - at - len), ...mentions.filter((m) => m.at > at).map((m) => m.at - at - len)].filter((i) => i >= 0);
      return rest.slice(0, ends.length ? Math.min(...ends) : rest.length);
    };
    const seen = new Set<string>();
    const add = (e: string) => { if (!seen.has(e)) { seen.add(e); errs.push(e); } };
    for (const v of s.matchAll(REACH_VERB)) {
      const sub = subjectAt(v.index!);
      if (!sub) continue;
      const head = s.slice(0, v.index!);
      const cut = Math.max(...[...head.matchAll(new RegExp(BREAK.source, "g"))].map((m) => m.index! + m[0].length), 0);
      const before = head.slice(cut).split(/\s+/).slice(-4).join(" ");
      if (NEGATION.test(before)) continue;
      const after = masked(sub, object(v.index!, v[0].length));
      // A name the object itself sets apart ("boroughs but not Philadelphia", "all other than Pittsburgh") is not claimed.
      const claimed = (n: { rx: RegExp }) => { const m = new RegExp(n.rx.source, n.rx.flags.replace("g", "")).exec(after); return !!m && !/\b(not|other than|except|excluding|but)\b/i.test(after.slice(0, m.index)); };
      const bad = sub.notReached.find((n) => claimed(n) && !sub.reached.some((r) => r.label === n.label));
      if (bad) add(`${where}: says ${sub.id} ${v[0].toLowerCase()} ${bad.label}, which its reach record excludes: "${raw}"`);
    }
    for (const v of s.matchAll(EXCLUDE)) {
      const sub = subjectAt(v.index!);
      if (!sub) continue;
      const after = object(v.index!, v[0].length);
      const bad = sub.reached.find((n) => n.rx.test(after) && !sub.notReached.some((r) => r.label === n.label));
      if (bad) add(`${where}: says ${sub.id} ${v[0].toLowerCase()} ${bad.label}, which its reach record covers: "${raw}"`);
    }
    // A place whose reach record is uncertain, named as the object of a reach verb or exclusion phrase tied to its
    // statute: the sentence needs a hedge (D-201). Names the statute settles (reached or not, e.g. a county named
    // after the city) are masked first.
    // A statute with a required caveat (SB 1346 / the MPC, D-204) needs that caveat itself; others a hedge.
    // "confirmed" never goes with a statement of an uncertain reach (D-204): such a sentence fails even with the caveat.
    const hedged = (sub: Subject) => sub.requiredCaveat ? s.includes(sub.requiredCaveat) && !/\bconfirm(?:ed|s|ing)?\b/i.test(s)
      : HEDGE.test(s) || sub.uncertain.some((u) => u.decision && u.decision.split(/;\s*/).some((d) => d && s.includes(d)));
    // The place as the subject: the statute is named after the phrase.
    for (const v of s.matchAll(PASSIVE)) {
      // The statute named after the phrase ("... is not governed by the MPC"), else before it ("Under SB 1346, ... are excluded").
      const sub = mentions.filter((m) => m.at > v.index!).sort((a, b) => a.at - b.at)[0]?.sub ?? mentions.filter((m) => m.at < v.index!).sort((a, b) => b.at - a.at)[0]?.sub
        ?? subs.find((x) => x.id === fallback);
      if (!sub?.uncertain.length || hedged(sub)) continue;
      const head = s.slice(0, v.index!);
      const cut = Math.max(...[...head.matchAll(new RegExp(BREAK.source, "g"))].map((m) => m.index! + m[0].length), 0);
      const clause = head.slice(cut);
      for (const u of sub.uncertain) if (new RegExp(u.rx.source, u.rx.flags.replace("g", "")).test(clause))
        add(`${where}: states the reach of ${sub.id} for ${u.label} with no ${sub.requiredCaveat ? `caveat ('${sub.requiredCaveat}', and never "confirmed")` : "hedge"} (its reach record is uncertain; the model runs the project reading ${u.decision}, not a court decision): "${raw}"`);
    }
    for (const v of [...s.matchAll(REACH_VERB), ...s.matchAll(EXCLUDE)]) {
      const sub = subjectAt(v.index!);
      if (!sub?.uncertain.length || hedged(sub)) continue;
      // Mask settled names by their full label only (D-204 review): a short form of a settled class ("first class" of
      // "county of the first class") must not hide an uncertain city class.
      const settled = [...sub.reached, ...sub.notReached].filter((r) => !sub.uncertain.some((x) => x.label === r.label));
      // A postpositive participle ("Philadelphia and Pittsburgh excluded", "... left out") reads back over its clause.
      const back = /^(?:excluded|left out|not reached)$/i.test(v[0]) ? s.slice(Math.max(0, ...[...s.slice(0, v.index!).matchAll(/[;:(]|, (?:which|where|so|but)\b/g)].map((m) => m.index! + m[0].length)), v.index!) : "";
      const obj = settled.reduce((x, r) => x.replace(new RegExp(`\\b${esc(r.label)}\\b`, "gi"), (q) => "\u2063".repeat(q.length)), `${back} ${object(v.index!, v[0].length)}`);
      for (const u of sub.uncertain) if (new RegExp(u.rx.source, u.rx.flags.replace("g", "")).test(obj))
        add(`${where}: states the reach of ${sub.id} for ${u.label} with no ${sub.requiredCaveat ? `caveat ('${sub.requiredCaveat}', and never "confirmed")` : "hedge"} (its reach record is uncertain; the model runs the project reading ${u.decision}, not a court decision): "${raw}"`);
    }
    // "confirmed" in any sentence that names a required-caveat statute (or is about it) and one of its uncertain places
    // fails outright (D-204 review), whatever the sentence's verb: the reach is a question for counsel.
    if (/\bconfirm(?:ed|s|ing)?\b/i.test(s)) for (const sub of subs.filter((x) => x.requiredCaveat && x.uncertain.length && (mentions.some((m) => m.sub === x) || x.id === fallback)))
      for (const u of sub.uncertain) if (new RegExp(u.rx.source, u.rx.flags.replace("g", "")).test(s))
        add(`${where}: states the reach of ${sub.id} for ${u.label} with no caveat ('${sub.requiredCaveat}', and never "confirmed") (its reach record is uncertain; the model runs the project reading ${u.decision}, not a court decision): "${raw}"`);
    // A place the statute does not reach, named in a clause with no exclusion word (only in a sentence that states
    // something: a table cell or a list of names is not checked by this rule). A colon or semicolon list inherits its
    // head's wording ("Not reached: A; B").
    const states = /\b(is|are|was|were|be|would|will|gains?|gets?|receives?|counts?|counted|covers?|reach(?:es)?|applies|apply|adds?|gives?|runs?|includes?|allows?|governs?|low|high)\b/i.test(s);
    for (const sub of states ? subs : []) for (const n of sub.notReached) {
      if (sub.reached.some((r) => r.label === n.label)) continue;
      for (const m of masked(sub, s).matchAll(new RegExp(n.rx.source, n.rx.flags.includes("g") ? n.rx.flags : n.rx.flags + "g"))) {
        if (subjectAt(m.index!) !== sub) continue;
        const head = s.slice(0, m.index!);
        const CLAUSE = /, (?:which|where|so|but)\b/g;
        const breaks = [...head.matchAll(CLAUSE)];
        const tail = s.slice(m.index!);
        const end = tail.search(/, (?:which|where|so|but)\b/);
        const clause = head.slice(breaks.length ? breaks.at(-1)!.index! + breaks.at(-1)![0].length : 0) + (end >= 0 ? tail.slice(0, end) : tail);
        if (!EXCLUDED_NEAR.test(clause)) add(`${where}: names ${n.label} in a clause about ${sub.id} with no exclusion word (its reach record excludes it): "${raw}"`);
      }
    }
  }
  return errs;
}
