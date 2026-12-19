/**
 * "What it means for my town" (D-540): a constituent page. A reader types a Pennsylvania town or an address; the page
 * finds the municipality on this device (lib/town/lookup.ts against bundles/pa/town.json, loaded whole before anything
 * is typed) and shows whether the bill reaches it, its lots and its likely homes with the range and the cards' caution
 * label, the bill across the state (the answer card), a drawing of the kinds of homes the bill allows, a read-aloud
 * button, a QR code and a one-page printable handout. English and Spanish; the Spanish says it is not yet reviewed.
 * The state lives after "#" in the address, which the browser never sends; no request depends on what is typed.
 */
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { fetchReader } from "../../../lib/loader.ts";
import { parseAnswers, type AnswersFile } from "../../../lib/answers.ts";
import { lockedAdu, resultLabel, type LockedAdu } from "../../../lib/resultLabels.ts";
import { TOWN_BILLS, type Town, type TownBill, type TownFile } from "../../../lib/town/data.ts";
import { lookupTown, suggestTowns, townsIn, type LookupResult } from "../../../lib/town/lookup.ts";
import { billChoiceLabel, statewideOf, townTitle, townView, viewText, type Lang, type TownView } from "../../../lib/town/text.ts";
import { DEFAULT_STATE, UI, parseTownHash, townHash, type TownState } from "../../../lib/town/ui.ts";
import { diedLine } from "../hero/rulings.ts";
import { ReadAloud } from "./ReadAloud.tsx";
import { StreetIllustration } from "./StreetIllustration.tsx";
import { QrCode } from "./QrCode.tsx";
import { STATE_NAMES, askedState } from "../NotCovered.tsx";
import { readParam } from "../url.ts";

const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);
/** Brings the answer into view after a town is found (on a phone it sits below the search). */
const showResult = () => window.requestAnimationFrame(() => document.querySelector(".town-result")?.scrollIntoView({ block: "start" }));

interface Loaded { file: TownFile; answers: AnswersFile; bills: unknown; watch: unknown; adu: LockedAdu | null }

function useTownData(): { data: Loaded | null; error: string | null } {
  const [s, setS] = useState<{ data: Loaded | null; error: string | null }>({ data: null, error: null });
  useEffect(() => {
    let live = true;
    // fixed files, fetched before anything is typed: what a reader types is never part of a request
    Promise.all([reader.json("pa/town.json"), reader.json("pa/answers.json"), reader.json("pa/bills.json"), reader.json("bill_watch.json").catch(() => null), reader.json("accuracy.json").catch(() => null)])
      .then(([t, a, b, w, acc]) => { if (live) setS({ data: { file: t as TownFile, answers: parseAnswers(a), bills: b, watch: w, adu: lockedAdu(acc as Parameters<typeof lockedAdu>[0]) }, error: null }); })
      .catch((e: unknown) => { if (live) setS({ data: null, error: e instanceof Error ? e.message : String(e) }); });
    return () => { live = false; };
  }, []);
  return s;
}

function useHashState(): [TownState, (s: Partial<TownState>) => void] {
  const [s, setS] = useState<TownState>(() => (typeof window === "undefined" ? DEFAULT_STATE : parseTownHash(window.location.hash)));
  useEffect(() => {
    const on = () => setS(parseTownHash(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const set = (p: Partial<TownState>) => setS((old) => {
    const next = { ...old, ...p };
    window.history.replaceState(null, "", townHash(next));
    return next;
  });
  return [s, set];
}

export function buildView(d: Loaded, town: Town | null, bill: TownBill, lang: Lang): TownView {
  const choice = d.answers.choices.find((c) => c.id === bill) ?? null;
  return townView({
    file: d.file, town, bill, lang,
    label: choice ? resultLabel(choice, d.adu) : null, adu: d.adu,
    died: diedLine(d.bills, d.watch, "PA", bill),
    statewide: statewideOf(d.answers, bill),
  });
}

function Lines({ view }: { view: TownView }) {
  return (
    <>
      {view.sections.map((s) => (
        <section key={s.id} className={`town-section town-section-${s.id}`} aria-labelledby={`town-h-${s.id}`} data-section={s.id}>
          <h2 id={`town-h-${s.id}`}>{s.heading}</h2>
          {s.lines.map((l, i) => <p key={i} className={`town-line${l.kind ? ` town-line-${l.kind}` : ""}`} data-kind={l.kind ?? "text"}>{l.text}</p>)}
        </section>
      ))}
    </>
  );
}

function Handout({ view, kind, url, lang, shown, data, bill }: {
  view: TownView; kind: "adu" | "middle"; url: string; lang: Lang; shown: boolean; data: Loaded; bill: TownBill;
}) {
  const t = UI[lang];
  const en = lang === "en";
  const years = data.answers.forecast_years;
  const choice = data.answers.choices.find((c) => c.id === bill);
  const run = choice && data.answers.runs[choice.run];
  const date = run?.data_versions.map((d) => d.fetched_at).filter((d): d is string => !!d).sort().at(-1)?.slice(0, 10);
  const section = (id: string) => {
    const s = view.sections.find((entry) => entry.id === id);
    if (!s) return null;
    return (
      <section data-section={s.id}>
        <h2>{s.heading}</h2>
        {s.lines.map((l, i) => <p key={i} className={`town-line${l.kind ? ` town-line-${l.kind}` : ""}`}>{l.text}</p>)}
      </section>
    );
  };
  const local = view.sections.some((s) => s.id === "reach");
  return (
    <article className={`town-handout${shown ? " town-handout-shown" : ""}`} lang={lang} aria-label={t.handoutTitle} data-handout="true">
      <p className="town-handout-kicker">{t.handoutTitle} · {en ? "Typical economy" : "Economía típica"}
        {years.length > 0 && <> · {years[0]} {en ? "to" : "a"} {years.at(-1)}</>}
      </p>
      <h1 className="town-handout-title">{view.title}</h1>
      {section("review")}
      <div className="town-handout-grid">
        <div className="town-handout-text">
          {section("bill")}
          {section("reach")}
          {section("homes")}
          {section("card")}
        </div>
        <div className="town-handout-side">
          <StreetIllustration kind={kind} view={view} />
          {section("lots")}
          <div className="town-handout-qr">
            <QrCode text={url} label={t.qrLabel} />
            <p className="text-note">{t.qrCaption}<br /><a className="town-url" href={url}>{url}</a></p>
          </div>
        </div>
      </div>
      <footer className="town-handout-foot">
        <p>{en ? "Statewide run" : "Cálculo estatal"} {run?.run_id ?? (en ? "unavailable" : "no disponible")}
          {local && <> · {en ? "Lot data run" : "Cálculo de terrenos"} {data.file.sources.funnel_run.run_id}</>}
          {date && <> · {en ? "Data as of" : "Datos al"} {date}</>}
        </p>
        <p>{view.sections.find((s) => s.id === "privacy")?.lines[0]?.text} {t.handoutFoot}</p>
      </footer>
    </article>
  );
}

/**
 * r6fix (D-557; senator, round 6): /town/?state=TX once answered "Austin" with Austin Borough, Pennsylvania. Outside
 * Pennsylvania the page answers with no Pennsylvania place: it sends the reader to the front page's Find, which works
 * in every state and DC.
 */
export function OtherStateTown({ abbr, lang }: { abbr: string; lang: Lang }) {
  const t = UI[lang];
  const name = STATE_NAMES[abbr] ?? abbr;
  return (
    <div className="town-page" lang={lang} data-town-other-state={abbr}>
      <div className="town-screen">
        <h1 className="town-title">{t.pageTitle}</h1>
        <div className="notice" role="status">
          <p>{t.otherStateLine(name)}</p>
          <p><a className="button button-primary" href={`${BASE}?state=${abbr}`} data-town-front={abbr}>{t.otherStateLink(name.replace(/^the /, ""))}</a></p>
          <p className="text-small"><a href={`${BASE}town/?state=PA`}>{t.paLink}</a></p>
        </div>
      </div>
    </div>
  );
}

export function TownPage() {
  const asked = typeof window === "undefined" ? null : askedState(readParam("state"));
  const lang = typeof window === "undefined" ? "en" : parseTownHash(window.location.hash).lang;
  if (asked && asked !== "PA") return <OtherStateTown abbr={asked} lang={lang} />;
  return <PaTownPage />;
}

function PaTownPage() {
  const { data, error } = useTownData();
  const [st, set] = useHashState();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<LookupResult | null>(null);
  const [handout, setHandout] = useState(false);
  const t = UI[st.lang];
  useEffect(() => { document.documentElement.lang = st.lang; }, [st.lang]);
  const town = data && st.town ? data.file.towns.find((x) => x.id === st.town) ?? null : null;
  // During an unresolved search neither the previous town nor a statewide
  // fallback should be available to the printer, QR view or read-aloud control.
  const pending = !!(result && !result.town) || (!!query.trim() && !result) || (!!st.town && !!data && !town);
  const view = useMemo(() => (data ? buildView(data, town, st.bill, st.lang) : null), [data, town, st.bill, st.lang]);
  useEffect(() => { if (view) document.title = `${pending ? t.pageTitle : view.title} | Glassbox Housing`; }, [view, pending, t.pageTitle]);
  useEffect(() => {
    const clear = () => { setQuery(""); setResult(null); setHandout(false); };
    window.addEventListener("hashchange", clear);
    return () => window.removeEventListener("hashchange", clear);
  }, []);
  if (error) return <p className="notice" role="alert">{t.error} {error}</p>;
  if (!data || !view) return <p className="notice" aria-live="polite">{t.loading}</p>;
  const file = data.file;
  const kind = file.bills[st.bill].kind;
  const url = `${window.location.origin}${BASE}town/${townHash(st)}`;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const r = lookupTown(file, query);
    setResult(r);
    setHandout(false);
    set({ town: r.town?.id ?? null });
    if (r.town) showResult();
  };
  const choose = (id: string) => {
    const selected = file.towns.find((item) => item.id === id);
    if (!selected) return;
    set({ town: id });
    setHandout(false);
    setQuery(townTitle(selected.name));
    setResult({ town: selected, choices: [], zipCounties: [], zip: null, address: false });
    showResult();
  };
  const suggestions = query && !/\d/.test(query) && !result ? suggestTowns(file, query) : [];
  const countyName = (c: string) => file.counties[c]?.name ?? c;
  const list = result && !result.town ? (result.choices.length ? result.choices : result.zipCounties.length ? townsIn(file, result.zipCounties) : []) : [];
  const caution = result?.town && result.address ? townsIn(file, [result.town.county]) : [];
  const option = (x: Town) => <option key={x.id} value={x.id}>{townTitle(x.name)}, {countyName(x.county)}</option>;
  return (
    <div className="town-page" lang={st.lang}>
      <div className="town-screen">
        <p className="town-lang"><a href={townHash({ ...st, lang: t.otherHref })} onClick={(e) => { e.preventDefault(); set({ lang: t.otherHref }); }} lang={t.otherHref} hrefLang={t.otherHref}>{t.other}</a></p>
        <h1 className="town-title">{t.pageTitle}</h1>
        <p className="town-intro">{t.intro} <span className="text-small" data-town-pa-only="1">{t.pennsylvaniaOnly} {t.otherStates} <a href={BASE}>{t.otherStatesLink}</a>.</span></p>
        <form className="town-search" role="search" onSubmit={submit} autoComplete="off">
          <label htmlFor="town-q">{t.searchLabel}</label>
          <div className="town-search-row">
            <input id="town-q" type="text" inputMode="text" value={query} placeholder={t.placeholder} onChange={(e) => { setQuery(e.target.value); setResult(null); setHandout(false); if (st.town) set({ town: null }); }} />
            <button type="submit" className="button button-primary">{t.find}</button>
          </div>
          {suggestions.length > 0 && (
            <ul className="town-suggest" aria-label={t.pick}>
              {suggestions.map((x) => <li key={x.id}><button type="button" className="town-suggest-btn" onClick={() => choose(x.id)}>{townTitle(x.name)}<span className="text-small">, {countyName(x.county)}</span></button></li>)}
            </ul>
          )}
          {result && !result.town && (
            <div className="notice town-pick" role="status">
              <p>{result.choices.length ? t.pickOne : result.zipCounties.length ? t.zipCounties(result.zipCounties.map(countyName).join(st.lang === "en" ? " or " : " o ")) : t.notFound}</p>
              <label className="visually-hidden" htmlFor="town-pick">{t.pick}</label>
              <select id="town-pick" value="" onChange={(e) => e.target.value && choose(e.target.value)}>
                <option value="">{t.pick}</option>
                {(list.length ? list : file.towns.slice().sort((a, b) => a.name.localeCompare(b.name))).map(option)}
              </select>
              {result.zip && <p className="text-note">{t.zipNote}</p>}
            </div>
          )}
          {caution.length > 1 && (
            <div className="notice town-pick" role="status" data-mail-town="caution">
              <p>{t.mailTown}</p>
              <label className="visually-hidden" htmlFor="town-pick-county">{t.pick}</label>
              <select id="town-pick-county" value={st.town ?? ""} onChange={(e) => choose(e.target.value)}>{caution.map(option)}</select>
            </div>
          )}
        </form>
        <fieldset className="town-bills">
          <legend>{t.billLegend}</legend>
          {TOWN_BILLS.map((b) => (
            <label key={b} className="town-bill">
              <input type="radio" name="town-bill" value={b} checked={st.bill === b} onChange={() => set({ bill: b })} />
              <span>{billChoiceLabel(file, b, st.lang)}</span>
            </label>
          ))}
        </fieldset>
        {(town || pending) && <p className="town-statewide-link"><button type="button" className="button" onClick={() => { set({ town: null }); setResult(null); setQuery(""); }}>{t.statewide}</button></p>}
        {!pending && <article className="town-result" aria-live="polite" data-town={town?.id ?? "state"} data-bill={st.bill}>
          <h2 className="town-result-title">{view.title}</h2>
          <div className="town-tools">
            <ReadAloud lines={viewText(view)} lang={st.lang} />
            <button type="button" className="button" onClick={() => window.print()} data-print="handout">{t.print}</button>
            <button type="button" className="button" onClick={() => setHandout(!handout)} aria-expanded={handout}>{handout ? t.hideHandout : t.seeHandout}</button>
          </div>
          <Lines view={view} />
          <section className="town-section town-section-street" aria-labelledby="town-h-street">
            <h2 id="town-h-street">{view.illustration.heading}</h2>
            <StreetIllustration kind={kind} view={view} />
          </section>
          <details className="town-sources">
            <summary>{t.sources}</summary>
            <ul>{view.sources.map((s) => <li key={s} className="text-small" lang="en">{s}</li>)}</ul>
          </details>
        </article>}
      </div>
      {pending
        ? <p className="town-print-pending">{t.pick}</p>
        : <Handout view={view} kind={kind} url={url} lang={st.lang} shown={handout} data={data} bill={st.bill} />}
    </div>
  );
}
