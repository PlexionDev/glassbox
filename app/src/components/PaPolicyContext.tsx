const acts = [
  {
    title: "Water supply before final approval",
    citation: "Act 58 of 2026 (SB 1287)",
    signed: "October 8, 2026",
    url: "https://www.palegis.us/statutes/unconsolidated/law-information?ActNum=0058.&SessInd=0&SessYr=2026&plPageNum=0565",
    summary: "Applicants must document water service before final subdivision and land development approval. This requirement excludes private wells owned and maintained by individual lot owners.",
  },
  {
    title: "Tracking affordable rentals",
    citation: "Act 21 of 2026 (SB 146), section 8061",
    signed: "July 12, 2026",
    url: "https://www.palegis.us/statutes/unconsolidated/law-information?ActNum=0021.&SessInd=0&SessYr=2026&plPageNum=0265",
    summary: "By December 31, 2027, the Pennsylvania Housing Finance Agency must publish a searchable list of qualifying rental properties with at least five units in programs it administers. The list must include dates when affordability rules may expire where the agency can obtain and share them.",
  },
  {
    title: "Accessible building standards",
    citation: "Act 16 of 2026 (SB 867)",
    signed: "May 6, 2026",
    url: "https://www.palegis.us/statutes/unconsolidated/law-information?ActNum=0016.&SessInd=0&SessYr=2026&plPageNum=0202",
    summary: "The state advisory board must weigh safety, costs and feasibility when it reviews updates to accessibility rules in the building code.",
  },
  {
    title: "Affordable housing tax credit",
    citation: "Act 45 of 2025 (HB 416), article XVI-W.1",
    signed: "November 12, 2025",
    url: "https://www.palegis.us/statutes/unconsolidated/law-information?ActNum=0045.&SessInd=0&SessYr=2025&plPageNum=0156",
    summary: "Pennsylvania established a state tax credit for building, restoring or preserving qualifying low-income housing.",
  },
];

export function PaPolicyContext() {
  return (
    <section aria-label="Pennsylvania housing policy" data-pa-policy-context>
      <h3>Housing needs and funding across Pennsylvania</h3>
      <p>
        The <a href="https://dced.pa.gov/housing-and-development/pennsylvania-housing-action-plan/" target="_blank" rel="noopener noreferrer">2026 Housing Action Plan</a>{" "}
        estimates Pennsylvania needs <strong>450,000 new homes by 2035</strong>. At the current pace of construction,
        the state expects to fall short by <strong>nearly 185,000 homes</strong>.
      </p>
      <p>
        On June 11, 2026, the state announced{" "}
        <a href="https://www.pa.gov/governor/newsroom/2026-press-releases/gov-shapiro-s-annual-increases-to-phare-fund-continue-for-afford" target="_blank" rel="noopener noreferrer">$93.4 million in PHARE awards</a>{" "}
        for 432 initiatives across all 67 counties. The funding covers rental assistance and repairs as well as new construction.
      </p>
      <p className="step-note">
        Glassbox estimates additional homes permitted over five years. A permit does not mean a home was built,
        so subtracting the permit estimate from the 2035 shortfall would overstate what we know.
      </p>
      <details>
        <summary>Four recent Pennsylvania laws affecting housing and development</summary>
        <p className="step-note">Glassbox does not estimate how many permits each of these laws adds.</p>
        <dl>
          {acts.map(act => (
            <div key={act.citation}>
              <dt><strong>{act.title}</strong></dt>
              <dd style={{ margin: "0 0 1rem" }}>
                <div className="step-note">
                  <a href={act.url} target="_blank" rel="noopener noreferrer">{act.citation}</a> · Signed {act.signed}
                </div>
                {act.summary}
              </dd>
            </div>
          ))}
        </dl>
      </details>
    </section>
  );
}
