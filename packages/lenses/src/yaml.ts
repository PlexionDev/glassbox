/**
 * Reader for the YAML subset the lenses package's own files use (thresholds.yaml).
 *
 * What:   parseYaml(text) -> value. Supports block mappings and sequences (a sequence may sit at its key's indent),
 *         "- key: value" items, comments, plain / single-quoted / double-quoted scalars, numbers, true/false, null/~,
 *         folded (>, >-) and literal (|, |-) block scalars, and one-line flow sequences and mappings (nesting allowed).
 *         Anything else (anchors, aliases, tags, multi-document streams, multi-line flow, duplicate keys, tabs) throws,
 *         as do plain scalars PyYAML (YAML 1.1) reads differently (yes/no/on/off, True, 1e5, 1_000, 08, 0x1F, .inf,
 *         1:2, dates): such a value must be quoted or written plainly. A test compares the result with PyYAML.
 * Why:    The package has no dependencies (LENSES-MOTOR-BUILD.md §4); a test compares this reader with PyYAML on
 *         the real file when the repo's Python environment is present.
 * Inputs: a string. Output: plain JSON-compatible values. No I/O.
 */

type Line = { indent: number; text: string; no: number };

function stripComment(s: string): string {
  let q: string | null = null;
  for (let i = 0; i < s.length; i++) {
    const c = s[i]!;
    if (q) { if (c === q) { if (q === "'" && s[i + 1] === "'") { i++; continue; } q = null; } else if (q === '"' && c === "\\") i++; continue; }
    if (c === '"' || c === "'") { if (i === 0 || /[\s:[{,-]/.test(s[i - 1]!)) q = c; continue; }
    if (c === "#" && (i === 0 || /\s/.test(s[i - 1]!))) return s.slice(0, i).trimEnd();
  }
  return s.trimEnd();
}

function scalar(raw: string, no: number): unknown {
  const s = raw.trim();
  if (s === "" || s === "~" || s === "null") return null;
  if (s === "true") return true;
  if (s === "false") return false;
  if (/^[&*!|>%@`]/.test(s)) throw new Error(`line ${no}: unsupported YAML construct "${s.slice(0, 20)}"`);
  if (s.startsWith('"')) {
    if (!/^"(?:[^"\\]|\\.)*"$/.test(s)) throw new Error(`line ${no}: unterminated or trailing text after a double-quoted string`);
    return JSON.parse(s.replace(/\\'/g, "'"));
  }
  if (s.startsWith("'")) {
    if (!/^'(?:[^']|'')*'$/.test(s)) throw new Error(`line ${no}: unterminated or trailing text after a single-quoted string`);
    return s.slice(1, -1).replace(/''/g, "'");
  }
  if (s.startsWith("[") || s.startsWith("{")) return flow(s, no);
  // Forms a YAML 1.1 reader (PyYAML) reads as something else are refused, never guessed: other spellings of booleans and
  // null, exponents, underscores, leading zeros, hex/octal, .inf/.nan, sexagesimal and dates.
  if (/^(?:y|n|yes|no|on|off|true|false|null)$/i.test(s)) throw new Error(`line ${no}: "${s}" is read differently by YAML 1.1 readers; write true, false or null, or quote it`);
  if (/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(s)) return Number(s);
  if (/^[-+]?\.(?:inf|nan)$/i.test(s) || /^[-+.]?\d/.test(s)) throw new Error(`line ${no}: "${s}" is not a plain decimal number; write one (e.g. 0.5, -2, 1500) or quote it`);
  if (/: |\s#/.test(s)) throw new Error(`line ${no}: plain scalar contains ": " or " #"; quote it`);
  return s;
}

/** A one-line flow collection ([...] or {...}, nesting allowed) of scalars. */
function flow(s: string, no: number): unknown {
  let i = 0;
  const ws = () => { while (s[i] === " ") i++; };
  const fail = (why: string): never => { throw new Error(`line ${no}: ${why} in flow collection at column ${i + 1}`); };
  const item = (stops: string): unknown => {
    ws();
    if (s[i] === "[" || s[i] === "{") return coll();
    let j = i;
    if (s[i] === '"') { j++; while (j < s.length && s[j] !== '"') j += s[j] === "\\" ? 2 : 1; j++; }
    else if (s[i] === "'") { j++; while (j < s.length && !(s[j] === "'" && s[j + 1] !== "'")) j += s[j] === "'" ? 2 : 1; j++; }
    else while (j < s.length && !stops.includes(s[j]!)) j++;
    const tok = s.slice(i, j);
    i = j;
    return scalar(tok, no);
  };
  const coll = (): unknown => {
    const open = s[i++];
    const close = open === "[" ? "]" : "}";
    const arr: unknown[] = [];
    const obj: Record<string, unknown> = {};
    ws();
    if (s[i] === close) { i++; return open === "[" ? arr : obj; }
    for (;;) {
      if (open === "[") arr.push(item(",]"));
      else {
        ws();
        const m = /^([^:"'[\]{},]+):(?=\s)/.exec(s.slice(i));
        if (!m) fail("expected key: value");
        const k = m![1]!.trim();
        i += m![0].length;
        if (Object.hasOwn(obj, k)) fail(`duplicate key ${k}`);
        obj[k] = item(",}");
      }
      ws();
      if (s[i] === ",") { i++; continue; }
      if (s[i] === close) { i++; break; }
      fail("expected , or " + close);
    }
    return open === "[" ? arr : obj;
  };
  const v = coll();
  ws();
  if (i !== s.length) fail("trailing text");
  return v;
}

const KEY = /^((?:"(?:[^"\\]|\\.)*")|(?:'(?:[^']|'')*')|[^\s"'#:[\]{},][^:#]*?)\s*:(?:\s+(.*))?$/;

class Parser {
  i = 0;
  readonly lines: Line[];
  readonly raw: string[];
  constructor(lines: Line[], raw: string[]) { this.lines = lines; this.raw = raw; }
  peek(): Line | undefined { return this.lines[this.i]; }

  block(indent: number): unknown {
    const l = this.peek();
    if (!l || l.indent < indent) return null;
    return l.text.startsWith("- ") || l.text === "-" ? this.seq(l.indent) : this.map(l.indent);
  }

  /** A block scalar (> or |) whose lines are more indented than `parent`. */
  blockScalar(style: string, parent: number, no: number): string {
    const folded = style.startsWith(">");
    const keep = style.endsWith("+");
    if (keep) throw new Error(`line ${no}: "+" chomping is not supported`);
    const strip = style.endsWith("-");
    const body: string[] = [];
    let ind = -1;
    let j = no; // raw index of the next physical line (no is 1-based line of the header)
    while (j < this.raw.length) {
      const r = this.raw[j]!;
      if (r.trim() === "") { body.push(""); j++; continue; }
      const n = r.length - r.trimStart().length;
      if (n <= parent) break;
      if (ind < 0) ind = n;
      if (n < ind) throw new Error(`line ${j + 1}: block scalar line less indented than its first line`);
      body.push(r.slice(ind));
      j++;
    }
    while (body.length && body[body.length - 1] === "") body.pop();
    while (this.i < this.lines.length && this.lines[this.i]!.no <= j) this.i++;
    let text: string;
    if (folded) {
      if (body.some((b) => /^\s/.test(b))) throw new Error(`line ${no}: more-indented lines in a folded scalar are not supported`);
      text = "";
      body.forEach((b, k) => { if (k === 0) text = b; else if (b === "") text += "\n"; else text += body[k - 1] === "" ? b : " " + b; });
    } else text = body.join("\n");
    return strip ? text : text + "\n";
  }

  value(rest: string | undefined, indent: number, no: number, childIndent: number): unknown {
    if (rest === undefined || rest === "") {
      const n = this.peek();
      if (n && (n.indent > indent || (n.indent === indent && (n.text.startsWith("- ") || n.text === "-") && childIndent === indent))) return this.block(n.indent);
      return null;
    }
    if (/^[>|][-+]?$/.test(rest)) return this.blockScalar(rest, indent, no);
    return scalar(rest, no);
  }

  map(indent: number): Record<string, unknown> {
    const out: Record<string, unknown> = {};
    for (let l = this.peek(); l && l.indent === indent && !l.text.startsWith("- ") && l.text !== "-"; l = this.peek()) {
      const m = KEY.exec(l.text);
      if (!m) throw new Error(`line ${l.no}: expected "key: value"`);
      const k = String(/^["']/.test(m[1]!) ? scalar(m[1]!, l.no) : m[1]!.trim());
      if (Object.hasOwn(out, k)) throw new Error(`line ${l.no}: duplicate key ${k}`);
      this.i++;
      out[k] = this.value(m[2], indent, l.no, indent);
    }
    const n = this.peek();
    if (n && n.indent > indent) throw new Error(`line ${n.no}: unexpected indentation`);
    return out;
  }

  seq(indent: number): unknown[] {
    const out: unknown[] = [];
    for (let l = this.peek(); l && l.indent === indent && (l.text.startsWith("- ") || l.text === "-"); l = this.peek()) {
      const rest = l.text === "-" ? "" : l.text.slice(2);
      const itemIndent = indent + 2 + (rest.length - rest.trimStart().length);
      const body = rest.trimStart();
      if (body === "-" || body.startsWith("- ")) throw new Error(`line ${l.no}: nested inline sequences ("- - x") are not supported`);
      if (body !== "" && KEY.test(body)) {
        // "- key: value" opens a mapping whose further keys sit at the item's indent.
        this.lines[this.i] = { indent: itemIndent, text: body, no: l.no };
        out.push(this.map(itemIndent));
      } else {
        this.i++;
        out.push(this.value(body, indent, l.no, -1));
      }
    }
    const n = this.peek();
    if (n && n.indent > indent) throw new Error(`line ${n.no}: unexpected indentation`);
    return out;
  }
}

export function parseYaml(text: string): unknown {
  const raw = text.split(/\r?\n/);
  const lines: Line[] = [];
  raw.forEach((r, k) => {
    if (/^\s*\t|^\t/.test(r)) throw new Error(`line ${k + 1}: tabs are not allowed for indentation`);
    if (/^(---|\.\.\.)\s*$/.test(r)) throw new Error(`line ${k + 1}: multi-document streams are not supported`);
    const t = stripComment(r);
    if (t.trim() === "") return;
    lines.push({ indent: t.length - t.trimStart().length, text: t.trim(), no: k + 1 });
  });
  const p = new Parser(lines, raw);
  const v = p.block(0);
  if (p.i < p.lines.length) throw new Error(`line ${p.lines[p.i]!.no}: unexpected content`);
  return v;
}
