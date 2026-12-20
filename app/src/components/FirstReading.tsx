/**
 * New housing bills, first reading (f7/record): every newly introduced housing bill the watch found in the working
 * states, with the day it was introduced and the day its reading was posted, the bill reader's found clauses (figures
 * for Pennsylvania only), and the districts it reaches. "My districts" is a list kept in this browser only: it picks out
 * the bills that reach the reader's districts. Nothing is sent to anyone; the feed file is there for a feed reader.
 * Reads app/public/bundles/first_reading.json (lib/firstReading.ts), each state's districts.json for district names,
 * and Pennsylvania's lever file for the figures.
 */
import { useEffect, useState } from "react";
import { readingStatus } from "../../lib/readingStatus.ts";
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
    let active = true;
    reader.json(`${st.toLowerCase()}/districts/districts.json`)
      .then((x) => { if (active) setRows(x as DistrictRow[]); })
      .catch(() => { if (active) setRows([]); });
    return () => { active = false; };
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
        <label>State <select value={st} onChange={(e) => { if (st !== e.target.value) { setRows([]); setSt(e.target.value); setD(""); } }}>{states.map((s) => <option key={s} value={s}>{f.states[s]!.name}</option>)}</select></label>{" "}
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
        ? <p data-my-bills="0">The records below list no new housing bill for your districts. Check the dates and gaps before relying on this list.</p>
        : <ul data-my-bills={hits.length}>{hits.map(({ bill, subs }) => <li key={bill.id}><a href={`#bill-${bill.id}`}>{bill.number}: {billTitle(bill)}</a> reaches {subs.map(nameOf).join(", ")}.</li>)}</ul>)}
    </section>
  );
}

// Public co-sponsorship notices checked separately from the first-reading feed.
// These links carry no bill ID, mapping or estimate.
const paNotices = [
  [17, "senate", "51075", "Housing costs and approvals", "A package covering transfer taxes, permitting and code review."],
  [14, "house", "50961", "Homes in commercial districts", "Allow apartments and mixed uses on certain sites zoned for offices, shops or parking."],
  [7, "senate", "50530", "Housing near transit", "Encourage apartments near major transit stops through local goals and incentives."],
  [7, "house", "50571", "Parking minimums", "Prevent municipalities from setting minimum numbers of vehicle parking spaces."],
  [1, "senate", "49710", "Accessory homes", "Allow accessory homes by right in certain single-family districts."],
  [1, "senate", "49748", "Starter homes", "Allow two to four homes on a lot in qualifying areas, depending on population density."],
] as const;

function PennsylvaniaNotices() {
  return <section className="panel" aria-labelledby="pa-proposals">
    <h2 id="pa-proposals">Pennsylvania proposals to watch</h2>
    <p>These selected co-sponsorship memos describe plans for the 2027 to 2028 session. On December 20, 2026, each record still showed no submission for introduction. Glassbox has no bill text to score for these proposals.</p>
    <div className="table-wrap"><table className="data-table">
      <caption>December 2026 · Each subject opens the original General Assembly memo</caption>
      <thead><tr><th scope="col">Circulated</th><th scope="col">Subject</th><th scope="col">What the sponsors propose</th></tr></thead>
      <tbody>{paNotices.map(([day, chamber, id, topic, summary]) => <tr key={id}>
        <td><time dateTime={`2026-12-${String(day).padStart(2, "0")}`}>Dec {day}</time><br />{chamber === "senate" ? "Senate" : "House"}</td>
        <th scope="row"><a href={`https://www.palegis.us/${chamber}/co-sponsorship/memo?memoID=${id}`} target="_blank" rel="noopener noreferrer">{topic}</a></th>
        <td>{summary}</td>
      </tr>)}</tbody>
    </table></div>
    <p className="step-note">The four Pennsylvania bills in Workspace are from the previous session. Similar subjects alone do not establish that a new proposal has the same terms.</p>
  </section>;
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
      <p>Review the clauses found in new housing bills and the districts they could reach. Check the dates below for each state. Figures are shown for Pennsylvania bills only; for the other states the clauses and levers are listed without a figure. Glassbox has not reviewed these bills' reach and clauses.</p>
      <PennsylvaniaNotices />
      <MyDistricts f={f} list={list} setList={setList} />
      <section className="panel" aria-labelledby="fr-states">
        <h2 id="fr-states">What was checked</h2>
        <p className="step-note">Session checks are separate from the housing data date. When a record could not be read, the number of new bills is unknown.</p>
        <div className="table-wrap"><table className="data-table">
          <thead><tr><th scope="col">Legislature</th><th scope="col">Latest check</th><th scope="col">Findings and limits</th></tr></thead>
          <tbody>{Object.entries(f.states).map(([k, s]) => {
            const status = readingStatus(s.verdict, s.checked);
            const count = f.bills.filter((b) => b.state === k).length;
            return <tr key={k} data-state-check={k} data-watch-status={status.kind}>
              <th scope="row">{s.name}<br /><span className="step-note">{s.session ?? "Current session"}</span></th>
              <td>{s.verdict === "read" ? "Read" : "Attempted"}<br /><time dateTime={s.checked ?? undefined}>{longDate(s.checked)}</time></td>
              <td>
                {s.verdict === "read" ? <>
                  <strong>{count === 0 ? "No newly introduced housing bill found" : `${count} newly introduced housing ${count === 1 ? "bill" : "bills"}`}.</strong>{" "}
                  {s.source === "official" ? `${s.name}'s official legislative record` : s.source}.
                </> : <>
                  <strong>Record unavailable.</strong> {s.reason ? s.reason[0]!.toUpperCase() + s.reason.slice(1) : "The legislative record could not be read."}
                </>}
                {status.note && <div className="step-note">{status.note}</div>}
              </td>
            </tr>;
          })}</tbody>
        </table></div>
      </section>
      {f.bills.length === 0
        ? <p data-first-reading="none">This release lists no new housing bills. Unavailable sessions and more recent filings are outside these records.</p>
        : f.bills.map((b, i) => <div id={`bill-${b.id}`} key={b.id}><BillRow b={b} f={lv} i={i} /></div>)}
    </>
  );
}
