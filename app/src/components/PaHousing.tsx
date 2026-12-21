import { paCounty, paDisplay, paRows, paSources, type PaMetric, type PaRow } from "../../lib/paHousing.ts";
import "../theme/pa-housing.css";

const labels: Record<PaMetric, string> = {
  rent: "Median monthly gross rent",
  rentShare: "Median share of income spent on gross rent",
  renters: "Renter households",
  severe: "Renter households spending at least half their income on gross rent",
  ownerCost: "Median monthly owner costs with a mortgage",
  value: "Median value of owner-occupied homes",
  income: "Median annual household income",
};

function Estimate({ metric, row }: { metric: PaMetric; row: PaRow }) {
  const [estimate, margin] = paDisplay(metric, row[metric]);
  return <td>{estimate}<small>± {margin}</small></td>;
}

export function PaHousing({ county, countyName }: { county?: string; countyName?: string }) {
  const local = county === undefined ? undefined : paCounty(county);
  if (county !== undefined && !local) return <p>Housing cost data are unavailable for this county.</p>;
  return <section className="pa-housing" aria-label="Housing costs and income">
    <table>
      <caption>
        <strong>Housing costs and income</strong>
        <span>Survey estimates for 2020 to 2024, in 2024 dollars. These figures describe past housing conditions and stay the same when you change the policy.</span>
        <span>Each ± shows the 90% margin of error. For the income share, it is in percentage points.</span>
      </caption>
      <thead><tr>
        <th scope="col">Measure</th>
        {local && <th scope="col">{countyName || "Selected county"}</th>}
        <th scope="col">Pennsylvania</th>
      </tr></thead>
      <tbody>{(Object.keys(labels) as PaMetric[]).map(metric => {
        const table = paSources[metric].columns[0].split("_")[0]!;
        return <tr key={metric}>
          <th scope="row">{labels[metric]}{" "}
            <a href={"https://api.census.gov/data/2024/acs/acs5/groups/" + table + ".html"}
              aria-label={"Census table " + table + " for " + labels[metric].toLowerCase()}>{table}</a>
          </th>
          {local && <Estimate row={local} metric={metric} />}
          <Estimate row={paRows["42"]!} metric={metric} />
        </tr>;
      })}</tbody>
    </table>
    <p>Gross rent includes utilities paid separately by renters. The rent median covers households paying cash rent.
      {" "}The income share is the median across households with a reported share.</p>
    <p>U.S. Census Bureau · <a href="https://www.census.gov/programs-surveys/acs/data/summary-file.2024.html">American Community Survey, five-year tables</a>
      {" · "}<a href="https://www2.census.gov/programs-surveys/acs/tech_docs/accuracy/MultiyearACSAccuracyofData2024.pdf">Margins of error (PDF)</a></p>
  </section>;
}
