/**
 * The words of the town page, its handout and its answer card, in English and Spanish (D-540).
 *
 * What: builds every line the page shows, prints and reads aloud for a town (or the whole state) and a bill, from the
 *       town bundle (lib/town/data.ts), the bill's statewide answer (bundles/pa/answers.json, typical economy), the
 *       card's caution label (lib/resultLabels.ts, the same label the answer cards carry, from the held-back ADU test
 *       record) and the bill's status line (bundles/pa/bills.json, through hero/rulings.ts diedLine). Written to be read
 *       at about an eighth-grade level (lib/town/readability.ts measures it; tests/app/town.test.ts holds it there).
 *       Figures are rounded for reading (roundFigure says how) and the page says so; the exact stored figures are in
 *       the sources list. The Spanish is a first translation that no fluent speaker has reviewed yet, and every
 *       Spanish view says so in both languages (REVIEW_LABEL).
 * Inputs/outputs: plain values; no I/O.
 */
import type { LockedAdu, ResultLabel } from "../resultLabels.ts";
import { RANGE_CHANCE } from "../knownFacts.ts";
import { roundHomes } from "../stats.ts";
import type { Town, TownBill, TownFigures, TownFile, Trio } from "./data.ts";
import type { AnswersFile } from "../answers.ts";

export type Lang = "en" | "es";
export const LANGS: Lang[] = ["en", "es"];

/** Paul's condition for the Spanish (D-540): shown on every Spanish view until a fluent speaker has checked it. */
export const REVIEW_LABEL = {
  en: "Translation not yet reviewed by a fluent speaker",
  es: "Traducción aún no revisada por una persona que hable español con fluidez",
} as const;
export const RANGE_CHANCE_ES = "en cuatro de cada cinco de los futuros simulados del modelo";

/** Display rounding: the app's home-count rule (lib/stats.ts roundHomes; D-549), so the page, the tool and the documents
 * give the same figure: under 100 as is; under 1,000 to the nearest 10; under 100,000 to the nearest 100; else three
 * significant figures. */
export function roundFigure(n: number): number {
  return roundHomes(n);
}
const fmt = (n: number) => roundFigure(n).toLocaleString("en-US");

/** "Abington township" -> "Abington Township" (the type word capitalised, as on a sign). */
export function townTitle(name: string): string {
  return name.replace(/\b(township|borough|city|town)\b/g, (w) => w[0]!.toUpperCase() + w.slice(1));
}
/** "Philadelphia city" -> "Philadelphia": the short name a sentence uses. */
export const shortName = (name: string): string => townTitle(name).replace(/\s+(City|Borough|Town)$/, "");

export interface Line { text: string; kind?: "label" | "figure" | "range" | "note" | "status" | "reach" | "review" | "privacy" | "plain" }
export interface Section { id: string; heading: string; lines: Line[] }
export interface TownView {
  lang: Lang;
  title: string;
  /** Lines for every view (page, handout, read aloud), in order. */
  sections: Section[];
  /** The caption under the street illustration. */
  illustration: { heading: string; caption: string; parts: Record<IllustrationPart, string> };
  sources: string[];
}
export type IllustrationPart = "house" | "cottage" | "garage" | "addition" | "duplex" | "fourplex" | "street";

export interface BillStatewide { name: string; mechanism: string; five_year: { p10: number; p50: number; p90: number } | null; src: string }

const BILL_DOES: Record<TownBill, Record<Lang, string[]>> = {
  hb2186: {
    en: ["It would let the owner of a house add one small extra home on the lot. People call this an ADU.", "It could be a cottage in the back yard, a home added to the house, or a garage made into a home.", "It would apply in every town that has zoning, by right. That means no special vote is needed."],
    es: ["Permitiría que el dueño de una casa agregue una vivienda pequeña adicional en su terreno. A esto se le llama ADU.", "Puede ser una casita en el patio de atrás, una vivienda unida a la casa o un garaje convertido en vivienda.", "Se aplicaría en todo pueblo que tenga reglas de zonificación, por derecho. Eso quiere decir que no hace falta un voto especial."],
  },
  sb1346: {
    en: ["It would let the owner of a house add one small extra home on the lot. People call this an ADU.", "It could be a cottage in the back yard, a home added to the house, or a garage made into a home.", "If the town does not answer a permit request in 14 days, the permit counts as approved."],
    es: ["Permitiría que el dueño de una casa agregue una vivienda pequeña adicional en su terreno. A esto se le llama ADU.", "Puede ser una casita en el patio de atrás, una vivienda unida a la casa o un garaje convertido en vivienda.", "Si el pueblo no responde a una solicitud de permiso en 14 días, el permiso se da por aprobado."],
  },
  hb2185: {
    en: ["It would allow buildings with two, three or four homes where only one house per lot is allowed now.", "It would also drop the rule that these homes must have parking spaces."],
    es: ["Permitiría edificios de dos, tres o cuatro viviendas donde hoy solo se permite una casa por terreno.", "También quitaría la regla de que estas viviendas deben tener lugares para estacionar."],
  },
};
const BILL_SHORT: Record<TownBill, Record<Lang, string>> = {
  hb2186: { en: "small extra homes on house lots (House bill)", es: "viviendas pequeñas adicionales en terrenos con casa (proyecto de la Cámara)" },
  sb1346: { en: "small extra homes on house lots (Senate bill)", es: "viviendas pequeñas adicionales en terrenos con casa (proyecto del Senado)" },
  hb2185: { en: "buildings with two to four homes (House bill)", es: "edificios de dos a cuatro viviendas (proyecto de la Cámara)" },
};
export const billChoiceLabel = (file: TownFile, bill: TownBill, lang: Lang): string => `${file.bills[bill].name}: ${BILL_SHORT[bill][lang]}`;

/** The caution label in the page's language: English as the cards carry it; Spanish translated, never dropped. */
export function labelText(label: ResultLabel | null, adu: LockedAdu | null, lang: Lang): string | null {
  if (!label) return null;
  if (lang === "en") return label.text;
  if (label.kind === "likely_high") {
    const test = "Ningún caso de reforma pronosticado antes de conocer su resultado ha pasado la prueba todavía (registro de pruebas).";
    return adu
      ? `Probablemente alto: en la prueba de ADU que se guardó aparte, los permisos reales fueron cerca de ${adu.ratio} veces la estimación, dentro de la banda registrada de ${adu.low} a ${adu.high}. ${test}`
      : `Probablemente alto: en la prueba de ADU que se guardó aparte, los permisos reales fueron menos que la estimación, dentro de la banda registrada. ${test}`;
  }
  if (label.mechanism === "missing_middle") return "Las pruebas muestran que el modelo da cifras altas para este tipo de reforma. Tome la cifra como un límite superior; el efecto real probablemente es menor.";
  return null;
}
/** A plain gloss after the label (the label itself stays word for word). */
function labelGloss(label: ResultLabel | null, lang: Lang): string | null {
  if (!label) return null;
  if (label.kind === "likely_high") return lang === "en"
    ? "In plain words: when we checked this kind of number against real permits, the real count was lower. So this number is likely too high."
    : "En palabras simples: cuando comparamos este tipo de cifra con permisos reales, la cifra real fue menor. Así que esta cifra probablemente es demasiado alta.";
  return lang === "en" ? "In plain words: this is a what-if, not a main result. The real number is likely lower." : "En palabras simples: esto es un supuesto, no un resultado principal. La cifra real probablemente es menor.";
}

/** The bill's status in the page's language, from the data's died line (never fixed text). */
export function statusText(bill: string, died: string | null, lang: Lang): string | null {
  if (!died) return null;
  if (lang === "en") return `${bill}: ${died}`;
  const y = /(\d{4}) to (\d{4})/.exec(died);
  return `${bill}: no se aprobó y terminó con la sesión ${y ? `de ${y[1]} a ${y[2]}` : "legislativa"}; se analiza como propuesta.`;
}

const between = (q: Trio, lang: Lang) => lang === "en"
  ? `Between ${fmt(q[0])} and ${fmt(q[2])} ${RANGE_CHANCE}.`
  : `Entre ${fmt(q[0])} y ${fmt(q[2])} ${RANGE_CHANCE_ES}.`;
const about = (n: number, lang: Lang) => (roundFigure(n) === 0 ? (lang === "en" ? "close to zero" : "casi cero") : `${lang === "en" ? "about" : "cerca de"} ${fmt(n)}`);

function reachLines(bill: string, f: TownFigures | undefined, place: string, lang: Lang): Line[] {
  const en = lang === "en";
  if (!f || f.r === "not_reached") return [{ kind: "reach", text: en ? `No. ${bill} does not reach ${place}, so it adds no homes here.` : `No. ${bill} no llega a ${place}, así que no agrega viviendas aquí.` }];
  if (f.r === "reached") return [{ kind: "reach", text: en ? `Yes. ${bill} reaches ${place}.` : `Sí. ${bill} llega a ${place}.` }];
  const q = en ? `Maybe. Whether ${bill} reaches ${place} is a question for counsel. That means it is a legal question that is not settled.`
    : `Tal vez. Si ${bill} llega a ${place} es una pregunta para los abogados. Es decir, es una pregunta legal que no está resuelta.`;
  const r = f.reading === "covered"
    ? (en ? `Glassbox reads the bill as covering ${place}, so it counts the homes here.` : `Glassbox entiende que el proyecto sí cubre ${place}, así que cuenta las viviendas de aquí.`)
    : (en ? `Glassbox reads the bill as not covering ${place}, so it counts no homes here. That is a reading, not a settled zero.` : `Glassbox entiende que el proyecto no cubre ${place}, así que no cuenta viviendas aquí. Es una forma de leer la ley, no un cero seguro.`);
  return [{ kind: "reach", text: q }, { kind: "reach", text: r }];
}

export interface ViewInput {
  file: TownFile;
  town: Town | null;
  bill: TownBill;
  lang: Lang;
  label: ResultLabel | null;
  adu: LockedAdu | null;
  died: string | null;
  statewide: BillStatewide | null;
}

export function townView(o: ViewInput): TownView {
  const { file, town, bill, lang } = o;
  const en = lang === "en";
  const name = file.bills[bill].name;
  const place = town ? shortName(town.name) : "Pennsylvania";
  const f = town?.b[bill];
  const counted = !town || (f && (f.r === "reached" || (f.r === "uncertain" && f.reading === "covered")));
  const kind = file.bills[bill].kind;
  const sections: Section[] = [];
  const head: Line[] = [];
  const st = statusText(name, o.died, lang);
  if (st) head.push({ kind: "status", text: st });
  head.push(...BILL_DOES[bill][lang].map((text) => ({ text })));
  sections.push({ id: "bill", heading: en ? `What ${name} would do` : `Qué haría ${name}`, lines: head });

  const lt = labelText(o.label, o.adu, lang);
  const gloss = labelGloss(o.label, lang);
  const labelLines: Line[] = [...(lt ? [{ kind: "label" as const, text: lt }] : []), ...(gloss ? [{ kind: "plain" as const, text: gloss }] : [])];
  if (o.label?.kind === "demoted") labelLines.push({ kind: "note", text: en ? "Shown as a what-if, not as a main result." : "Se muestra como un supuesto, no como un resultado principal." });

  if (town) {
    sections.push({ id: "reach", heading: en ? `Does it reach ${place}?` : `¿Llega a ${place}?`, lines: reachLines(name, f, place, lang) });
    if (counted && f) {
      const lots: Line[] = [];
      const what = kind === "adu" ? (en ? "a small extra home" : "una vivienda pequeña adicional") : (en ? "a building with two to four homes" : "un edificio de dos a cuatro viviendas");
      if (f.lots && f.lots[1] > 0) lots.push({ kind: "figure", text: en ? `Lots where the bill would allow ${what}: ${about(f.lots[1], lang)}.` : `Terrenos donde el proyecto permitiría ${what}: ${about(f.lots[1], lang)}.` });
      if (f.room && f.lots && f.lots[1] > 0) lots.push({ kind: "figure", text: en ? `Lots with room for it: ${about(f.room[1], lang)}.` : `Terrenos con espacio para hacerlo: ${about(f.room[1], lang)}.` });
      if (!lots.length) lots.push({ text: en ? `The data have no lots for this bill in ${place}.` : `Los datos no tienen terrenos para este proyecto en ${place}.` });
      lots.push({ kind: "note", text: en ? "Most lots will not get new homes. These counts show where the law would allow them." : "La mayoría de los terrenos no tendrán viviendas nuevas. Estas cifras muestran dónde la ley las permitiría." });
      sections.push({ id: "lots", heading: en ? `Lots in ${place}` : `Terrenos en ${place}`, lines: lots });
      const homes: Line[] = [...labelLines];
      if (f.homes) {
        homes.push({ kind: "figure", text: en ? `Additional homes likely permitted in ${place} in five years: ${about(f.homes[1], lang)}.` : `Viviendas adicionales que probablemente reciban permiso de construcción en ${place} en cinco años: ${about(f.homes[1], lang)}.` });
        homes.push({ kind: "range", text: between(f.homes, lang) });
      } else homes.push({ text: en ? `The data have no figure for likely homes in ${place}.` : `Los datos no tienen una cifra de viviendas probables en ${place}.` });
      const c = file.counties[town.county];
      const ch = c?.b[bill]?.homes;
      if (c && ch && c.name !== `${place} County`) {
        homes.push({ kind: "figure", text: en ? `All of ${c.name}: ${about(ch[1], lang)}. ${between(ch, lang)}` : `Todo el condado de ${c.name.replace(/ County$/, "")}: ${about(ch[1], lang)}. ${between(ch, lang)}` });
        homes.push({ kind: "note", text: en ? `The number for ${place} is its share of the county's number. It is split by how many of these homes fit on each town's land.` : `La cifra de ${place} es su parte de la cifra del condado. Se reparte según cuántas de estas viviendas caben en el terreno de cada pueblo.` });
      }
      sections.push({ id: "homes", heading: en ? "Additional homes permitted in five years" : "Viviendas adicionales con permiso en cinco años", lines: homes });
    }
  }

  // the answer card: the bill across the state
  const card: Line[] = [];
  // the card's caution label goes with the statewide figure unless the town's figures above already carry it
  if (!sections.some((s) => s.id === "homes")) card.push(...labelLines);
  const sw = o.statewide?.five_year;
  if (sw) {
    const q: Trio = [sw.p10, sw.p50, sw.p90];
    card.push({ kind: "figure", text: en ? `Additional homes likely permitted in all of Pennsylvania in five years: ${about(sw.p50, lang)}.` : `Viviendas adicionales que probablemente reciban permiso de construcción en todo Pennsylvania en cinco años: ${about(sw.p50, lang)}.` });
    card.push({ kind: "range", text: between(q, lang) });
  } else card.push({ text: en ? "The data have no statewide figure for this bill." : "Los datos no tienen una cifra estatal para este proyecto." });
  card.push({ kind: "note", text: en ? "These are extra homes compared with today's law. Numbers are rounded." : "Son viviendas adicionales comparadas con la ley de hoy. Las cifras están redondeadas." });
  sections.push({ id: "card", heading: en ? `${name} across Pennsylvania` : `${name} en todo Pennsylvania`, lines: card });

  sections.push({ id: "privacy", heading: en ? "Your privacy" : "Su privacidad", lines: [{ kind: "privacy", text: en
    ? "This page found your town on your own device. It sent nothing anywhere, and it keeps no record."
    : "Esta página buscó su pueblo en su propio aparato. No envió nada a ningún lugar y no guarda ningún registro." }] });
  if (!en) sections.unshift({ id: "review", heading: "Aviso", lines: [{ kind: "review", text: `${REVIEW_LABEL.es}. ${REVIEW_LABEL.en}.` }] });

  const illustration = kind === "adu"
    ? { heading: en ? "What these homes could look like on a street" : "Cómo se verían estas viviendas en una calle",
        caption: en ? "Drawing only. It is not a picture of any real street, house or lot. It shows the kinds of homes the bill allows. Sizes are not to scale."
          : "Solo es un dibujo. No es la imagen de ninguna calle, casa ni terreno real. Muestra los tipos de vivienda que permite el proyecto. Los tamaños no están a escala." }
    : { heading: en ? "What these homes could look like on a street" : "Cómo se verían estas viviendas en una calle",
        caption: en ? "Drawing only. It is not a picture of any real street, house or lot. It shows the kinds of buildings the bill allows. Sizes are not to scale."
          : "Solo es un dibujo. No es la imagen de ninguna calle, casa ni terreno real. Muestra los tipos de edificio que permite el proyecto. Los tamaños no están a escala." };
  const parts: Record<IllustrationPart, string> = en
    ? { house: "A house there today", cottage: "Backyard cottage", garage: "Garage made into a home", addition: "Home added to the house", duplex: "Duplex: two homes", fourplex: "Fourplex: four homes", street: "Street" }
    : { house: "Una casa que ya existe", cottage: "Casita en el patio", garage: "Garaje convertido en vivienda", addition: "Vivienda unida a la casa", duplex: "Dúplex: dos viviendas", fourplex: "Cuádruplex: cuatro viviendas", street: "Calle" };

  const t = town?.b[bill];
  const sources = [
    `${o.statewide ? `Statewide: ${o.statewide.src}` : "Statewide: no figure"}`,
    ...(town ? [
      `${town.name}: bundles/pa/funnel_geo/municipality/${town.id}.json#/bills/${bill}/settings/official (reach ${t?.r ?? "none"}; lots ${t?.lots?.join(", ") ?? "none"}; with room ${t?.room?.join(", ") ?? "none"}; likely homes P10, P50, P90 ${t?.homes?.join(", ") ?? "none"})`,
      `${file.counties[town.county]?.name ?? town.county}: ${file.counties[town.county]?.b[bill]?.src ?? "none"} (${file.counties[town.county]?.b[bill]?.homes?.join(", ") ?? "none"})`,
    ] : []),
    `Model run behind the funnel: ${file.sources.funnel_run.path} (run ${file.sources.funnel_run.run_id})`,
    `Lots are counted from Census homes and county parcel records; their range reflects how well the two match. Likely homes are the town's share of its county's run figure, split by homes that fit.`,
    `Rounding on screen: under 100 as is, under 1,000 to the nearest 10, under 100,000 to the nearest 100, else three significant figures.`,
  ];
  // r6fix (D-557; senator, round 6): the handout title names the county and the state, so a printed page cannot be read as another state's town
  const where = town ? `${townTitle(town.name)}, ${file.counties[town.county]?.name ?? town.county}, Pennsylvania` : "Pennsylvania";
  return { lang, title: en ? `What ${name} means for ${where}` : `Qué significa ${name} para ${where}`, sections, illustration: { ...illustration, parts }, sources };
}

/** Every line in reading order, for read aloud and the reading-level check (headings included). */
export function viewText(v: TownView): string[] {
  return [v.title, ...v.sections.flatMap((s) => [s.heading, ...s.lines.map((l) => l.text)]), v.illustration.heading, v.illustration.caption];
}

/** The bill's statewide answer, as the answer cards read it (typical economy). */
export function statewideOf(a: AnswersFile, bill: TownBill): BillStatewide | null {
  const i = a.choices.findIndex((c) => c.id === bill);
  const c = a.choices[i];
  if (!c) return null;
  const f = c.conditions.typical?.five_year;
  return { name: c.label, mechanism: c.mechanism, five_year: f ? { p10: f.p10, p50: f.p50, p90: f.p90 } : null, src: `bundles/pa/answers.json#/choices/${i}/conditions/typical/five_year (run ${a.runs[c.run]?.run_id ?? c.run}${f ? `; P10, P50, P90 ${f.p10}, ${f.p50}, ${f.p90}` : ""})` };
}

