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

export function PennsylvaniaNotices() {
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
