/**
 * New housing bills, first reading (f7/record): every newly introduced housing bill the watch found in the working
 * states, with the day it was introduced and the day its reading was posted, the bill reader's found clauses (figures
 * for Pennsylvania only), and the districts it reaches. "My districts" is a list kept in this browser only: it picks out
 * the bills that reach the reader's districts. Nothing is sent to anyone; the feed file is there for a feed reader.
 * Reads app/public/bundles/first_reading.json (lib/firstReading.ts), each state's districts.json for district names,
 * and Pennsylvania's lever file for the figures.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { actionText, billTitle, longDate, mappingOf } from "../../lib/billWatch.ts";
import { loadLevers, type LeversFile } from "../../lib/levers.ts";
import { forList, parseFirstReading, reachText, readList, subKey, writeList, type Chamber, type FirstReadingFile, type ReadBill, type Sub } from "../../lib/firstReading.ts";
import { AUTO_LABEL } from "../../lib/billMapper.ts";
import { MappedBillView, type Edits } from "./BillUpload.tsx";

const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);
const store = (): Storage | null => { try { return window.localStorage; } catch { return null; } };
interface DistrictRow { district: string; chamber: Chamber; name: string }

function BillRow({ b, f, i }: { b: ReadBill; f: LeversFile | null; i: number }) {
  const [edits, setEdits] = useState<Edits>({});
  return (
    <article className="panel fr-bill" data-first-reading={b.id} aria-labelledby={`fr-${i}`}>
      <h3 id={`fr-${i}`}><a href={b.official_url} rel="noopener noreferrer" target="_blank">{b.number ?? "Bill"}</a>: {billTitle(b)}</h3>
      <dl className="pc-facts">
        <dt>State</dt><dd>{b.state}{b.chamber ? `, ${b.chamber} bill` : ""}{b.sponsor ? `; prime sponsor ${b.sponsor}` : ""}</dd>
        <dt>Introduced</dt><dd>{b.introduced ? longDate(b.introduced) : "date not in the record"}</dd>
        <dt>First reading posted</dt><dd>{longDate(b.reading_posted)}</dd>
        <dt>Where it stands</dt><dd>{b.status ?? "on the official page"}. Last action: {actionText(b.last_action, b.last_action_date)}.</dd>
        <dt>Districts it reaches</dt><dd data-reach={b.reach.statewide ? "statewide" : "named"}>{reachText(b)}</dd>
      </dl>
      {b.mapping
        ? <details className="bw-map" open={i === 0}><summary>{AUTO_LABEL}: the clauses found{b.figures ? " and the figure" : ""}</summary>
          <MappedBillView f={b.figures ? f : null} mapping={mappingOf(b.mapping)} edits={edits} onEdits={setEdits} geo={{ kind: "state", id: null }} areaName="the whole state" idPrefix={`fr-${i}`} clausesOnly={!b.figures} />
        </details>
        : <p className="text-small" data-no-text="1">{b.text === "refused" ? "Its printed text could not be read under the project's access rules, so no clause is mapped and no figure is shown." : "No printed text is in the record yet, so no clause is mapped and no figure is shown."}</p>}
    </article>
  );
}

function MyDistricts({ f, list, setList }: { f: FirstReadingFile; list: Sub[]; setList: (l: Sub[]) => void }) {
  const states = Object.keys(f.states);
  const [st, setSt] = useState(states[0] ?? "PA");
  const [ch, setCh] = useState<Chamber>("house");
  const [rows, setRows] = useState<DistrictRow[]>([]);
  const [d, setD] = useState("");
  useEffect(() => {
    reader.json(`${st.toLowerCase()}/districts/districts.json`).then((x) => setRows(x as DistrictRow[])).catch(() => setRows([]));
  }, [st]);
  const options = rows.filter((r) => r.chamber === ch);
  const nameOf = (s: Sub) => `${f.states[s.state]?.name ?? s.state}: ${s.label ?? `${s.chamber === "house" ? "House" : "Senate"} district ${Number(s.district)}`}`;
  const add = () => {
    const pick = d || options[0]?.district;
    if (!pick) return;
    const s: Sub = { state: st, chamber: ch, district: pick, label: options.find((r) => r.district === pick)?.name };
    if (!list.some((x) => subKey(x) === subKey(s))) setList([...list, s]);
  };
  const hits = forList(f, list);
  return (
    <section className="panel" aria-labelledby="fr-mine">
      <h2 id="fr-mine">My districts</h2>
      <p className="text-small">Add the districts you follow. New bills that reach them are listed here first. The list stays in this browser only. Glassbox sends nothing: no email, text or message. To follow new bills from a feed reader, use the <a href={`${BASE}${f.feed}`}>feed file</a>; each entry names the districts it reaches.</p>
      <div className="fr-pick">
        <label>State <select value={st} onChange={(e) => { setSt(e.target.value); setD(""); }}>{states.map((s) => <option key={s} value={s}>{f.states[s]!.name}</option>)}</select></label>{" "}
        <label>Chamber <select value={ch} onChange={(e) => { setCh(e.target.value as Chamber); setD(""); }}><option value="house">House</option><option value="senate">Senate</option></select></label>{" "}
        <label>District <select value={d || options[0]?.district || ""} onChange={(e) => setD(e.target.value)}>{options.map((r) => <option key={r.district} value={r.district}>{r.name}</option>)}</select></label>{" "}
        <button type="button" className="button" onClick={add} disabled={!options.length}>Add to my list</button>
      </div>
      {list.length > 0 && (
        <ul className="fr-list" aria-label="Districts on my list">
          {list.map((s) => <li key={subKey(s)}>{nameOf(s)} <button type="button" className="button-link" onClick={() => setList(list.filter((x) => subKey(x) !== subKey(s)))} aria-label={`Remove ${nameOf(s)}`}>Remove</button></li>)}
        </ul>
      )}
      {list.length > 0 && (hits.length === 0
        ? <p data-my-bills="0">No newly introduced housing bill reaches the districts on your list yet.</p>
        : <ul data-my-bills={hits.length}>{hits.map(({ bill, subs }) => <li key={bill.id}><a href={`#bill-${bill.id}`}>{bill.number}: {billTitle(bill)}</a> reaches {subs.map(nameOf).join(", ")}.</li>)}</ul>)}
    </section>
  );
}

export function FirstReadingPage() {
  const [f, setF] = useState<FirstReadingFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [lv, setLv] = useState<LeversFile | null>(null);
  const [list, setListState] = useState<Sub[]>(() => readList(store()));
  const setList = (l: Sub[]) => { setListState(l); writeList(store(), l); };
  useEffect(() => { reader.json("first_reading.json").then((x) => setF(parseFirstReading(x))).catch((e: unknown) => setErr(String(e))); }, []);
  useEffect(() => {
    if (!f?.bills.some((b) => b.figures)) return;
    const r = fetchReader(`${BASE}bundles/pa`);
    loadLevers((p) => r.json(p)).then(setLv).catch(() => setLv(null));
  }, [f]);
  if (err) return <div role="alert" className="panel panel-error"><h1>New housing bills</h1><p>The first reading could not be loaded, so nothing is shown.</p></div>;
  if (!f) return <p aria-live="polite">Loading the first reading.</p>;
  return (
    <>
      <h1>New housing bills: first reading</h1>
      <p>Each newly introduced housing bill in Pennsylvania, New Hampshire, Kansas, Indiana and Oklahoma, read the day the daily check first finds it: the clauses the written rules find in its printed text, the levers they would set, and the districts it reaches. Figures are shown for Pennsylvania bills only; for the other states the clauses and levers are listed without a figure. Glassbox has not reviewed these bills' reach and clauses.</p>
      <MyDistricts f={f} list={list} setList={setList} />
      <section className="panel" aria-labelledby="fr-states">
        <h2 id="fr-states">What was checked</h2>
        <ul>
          {Object.entries(f.states).map(([k, s]) => (
            <li key={k} data-state-check={k}>
              <strong>{s.name}</strong>, {s.session ?? "current session"}: {s.verdict === "read"
                ? `${f.bills.filter((b) => b.state === k).length === 0 ? "no newly introduced housing bill" : `${f.bills.filter((b) => b.state === k).length} newly introduced housing bills`}. Checked ${longDate(s.checked)}. Source: ${s.source === "official" ? `${s.name}'s official legislative record` : `${s.source}, not ${s.name}'s own site`}.`
                : `not read on ${longDate(s.checked)}: ${s.reason ?? "refused under the project's access rules"}. No bill is listed or guessed.`}
            </li>
          ))}
        </ul>
      </section>
      {f.bills.length === 0
        ? <p data-first-reading="none">No newly introduced housing bill is in the record for these states yet. Bills appear here the day the daily check first finds them.</p>
        : f.bills.map((b, i) => <div id={`bill-${b.id}`} key={b.id}><BillRow b={b} f={lv} i={i} /></div>)}
    </>
  );
}
