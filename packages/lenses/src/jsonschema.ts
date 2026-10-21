/**
 * Minimal JSON Schema (2020-12 subset) validator for the lenses package's own schemas (a copy of packages/law/src/jsonschema.ts: the packages share no code).
 *
 * What:   validate(schema, value) -> list of errors ("" path = root). Supports type, const, enum, pattern,
 *         minLength, minimum, minItems, properties, required, additionalProperties (boolean or schema), items,
 *         oneOf, anyOf and local $ref ("#/$defs/<name>"). Any other keyword throws, so a schema can never rely on
 *         a rule that is silently not checked.
 * Why:    The package runs standalone with no dependencies (LENSES-MOTOR-BUILD.md §4); the contract test validates
 *         documents in both directions with it.
 * Inputs: a parsed schema and a parsed JSON value. Output: string[] (empty = valid). No I/O.
 */

export type Schema = Record<string, unknown>;

const ANNOTATIONS = new Set(["$schema", "$id", "title", "description", "$defs", "$comment"]);
const KEYWORDS = new Set(["type", "const", "enum", "pattern", "minLength", "minimum", "minItems", "properties", "required",
  "additionalProperties", "items", "oneOf", "anyOf", "$ref"]);

function typeOf(v: unknown): string {
  if (v === null) return "null";
  if (Array.isArray(v)) return "array";
  if (typeof v === "number") return Number.isInteger(v) ? "integer" : "number";
  return typeof v;
}

function typeMatches(want: string, v: unknown): boolean {
  const t = typeOf(v);
  return want === t || (want === "number" && t === "integer");
}

function resolveRef(root: Schema, ref: string): Schema {
  const m = /^#\/\$defs\/([A-Za-z0-9_-]+)$/.exec(ref);
  const defs = root["$defs"] as Record<string, Schema> | undefined;
  const target = m && defs ? defs[m[1]!] : undefined;
  if (!target) throw new Error(`unsupported or unknown $ref ${ref}`);
  return target;
}

function check(root: Schema, s: Schema, v: unknown, path: string, out: string[]): void {
  for (const k of Object.keys(s)) if (!KEYWORDS.has(k) && !ANNOTATIONS.has(k)) throw new Error(`schema keyword not supported: ${k} (at ${path || "/"})`);
  if (typeof s["$ref"] === "string") return check(root, resolveRef(root, s["$ref"]), v, path, out);
  const where = path || "/";
  if (s["type"] !== undefined) {
    const types = Array.isArray(s["type"]) ? (s["type"] as string[]) : [s["type"] as string];
    if (!types.some((t) => typeMatches(t, v))) { out.push(`${where}: expected ${types.join(" or ")}, got ${typeOf(v)}`); return; }
  }
  if ("const" in s && JSON.stringify(s["const"]) !== JSON.stringify(v)) out.push(`${where}: must equal ${JSON.stringify(s["const"])}`);
  if (Array.isArray(s["enum"]) && !(s["enum"] as unknown[]).some((e) => JSON.stringify(e) === JSON.stringify(v))) out.push(`${where}: must be one of ${JSON.stringify(s["enum"])}`);
  if (typeof v === "string") {
    if (typeof s["pattern"] === "string" && !new RegExp(s["pattern"], "u").test(v)) out.push(`${where}: does not match ${s["pattern"]}`);
    if (typeof s["minLength"] === "number" && [...v].length < s["minLength"]) out.push(`${where}: shorter than ${s["minLength"]}`);
  }
  if (typeof v === "number" && typeof s["minimum"] === "number" && v < s["minimum"]) out.push(`${where}: below ${s["minimum"]}`);
  if (Array.isArray(v)) {
    if (typeof s["minItems"] === "number" && v.length < s["minItems"]) out.push(`${where}: fewer than ${s["minItems"]} items`);
    if (s["items"] && typeof s["items"] === "object") v.forEach((x, i) => check(root, s["items"] as Schema, x, `${path}/${i}`, out));
  }
  if (typeOf(v) === "object") {
    const obj = v as Record<string, unknown>;
    const props = (s["properties"] ?? {}) as Record<string, Schema>;
    for (const r of (s["required"] ?? []) as string[]) if (!Object.hasOwn(obj, r)) out.push(`${where}: missing required ${r}`);
    for (const [k, x] of Object.entries(obj)) {
      if (Object.hasOwn(props, k)) check(root, props[k]!, x, `${path}/${k}`, out);
      else if (s["additionalProperties"] === false) out.push(`${where}: unexpected property ${k}`);
      else if (s["additionalProperties"] && typeof s["additionalProperties"] === "object") check(root, s["additionalProperties"] as Schema, x, `${path}/${k}`, out);
    }
  }
  for (const key of ["oneOf", "anyOf"] as const) {
    const alts = s[key] as Schema[] | undefined;
    if (!alts) continue;
    const passing = alts.filter((alt) => { const e: string[] = []; check(root, alt, v, path, e); return e.length === 0; }).length;
    if (key === "oneOf" && passing !== 1) out.push(`${where}: must match exactly one alternative (matched ${passing})`);
    if (key === "anyOf" && passing === 0) out.push(`${where}: must match at least one alternative`);
  }
}

/** Throws if any sub-schema anywhere in `s` uses a keyword this subset does not check. */
export function assertSupported(s: Schema, path = ""): void {
  for (const k of Object.keys(s)) if (!KEYWORDS.has(k) && !ANNOTATIONS.has(k)) throw new Error(`schema keyword not supported: ${k} (at ${path || "/"})`);
  if ("$ref" in s && Object.keys(s).some((k) => KEYWORDS.has(k) && k !== "$ref")) throw new Error(`keywords beside $ref are not checked (at ${path || "/"})`);
  const subs: [string, unknown][] = [];
  for (const k of ["properties", "$defs"]) for (const [n, x] of Object.entries((s[k] ?? {}) as Record<string, unknown>)) subs.push([`${path}/${k}/${n}`, x]);
  for (const k of ["items", "additionalProperties"]) if (s[k] && typeof s[k] === "object") subs.push([`${path}/${k}`, s[k]]);
  for (const k of ["oneOf", "anyOf"]) ((s[k] ?? []) as unknown[]).forEach((x, i) => subs.push([`${path}/${k}/${i}`, x]));
  for (const [p, x] of subs) assertSupported(x as Schema, p);
}

/** Errors of `value` against `schema` (empty when valid). Throws on a schema keyword this subset does not support. */
export function validate(schema: Schema, value: unknown): string[] {
  assertSupported(schema);
  const out: string[] = [];
  check(schema, schema, value, "", out);
  return out;
}
