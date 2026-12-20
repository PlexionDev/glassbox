/**
 * Front lane (Paul, 2026-12-10: "if i click new jersey everything is blank or straight broken"). A state that a page
 * does not cover gets a calm, light panel that says where its figures are, never an error box. The red box stays for
 * a covered state whose files fail their checks (BundleGate). Which states a page covers is read from the site's own
 * index (bundles/index.json) or the workspace's list, so the wording stays right as more states are added.
 */
import type { ReactNode } from "react";

const BASE = import.meta.env.BASE_URL;

/** The 50 states and DC, for naming a state the page does not cover. */
export const STATE_NAMES: Record<string, string> = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado", CT: "Connecticut", DE: "Delaware",
  DC: "the District of Columbia", FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa",
  KS: "Kansas", KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota",
  MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey",
  NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma", OR: "Oregon",
  PA: "Pennsylvania", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota", TN: "Tennessee", TX: "Texas", UT: "Utah",
  VT: "Vermont", VA: "Virginia", WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
};

/** "A, B and C" */
export const andList = (xs: string[]): string => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);

/** The two-letter code asked for in the address, upper case, or null when none or not two letters. */
export function askedState(raw: string | null): string | null {
  return raw && /^[A-Za-z]{2}$/.test(raw) ? raw.toUpperCase() : null;
}

export type Covered = { abbr: string; name: string };

/**
 * The panel. `page` names what is missing ("The district map"); `covered` lists the states that have it, each a link
 * to this page for that state (`hrefFor`); `children` may add a working State menu.
 */
export function NotCovered({ abbr, page, covered, hrefFor, children, stateData = true, h1 = false }: { abbr: string; page: string; covered: Covered[]; hrefFor: (abbr: string) => string; children?: ReactNode; stateData?: boolean; h1?: boolean }) {
  const name = STATE_NAMES[abbr];
  const title = name ? name.replace(/^the /, "The ") : `The state code ${abbr}`;
  const H = h1 ? "h1" : "h2"; // the page's heading where the panel is all the page shows
  if (abbr === "MT") return (
    <section className="panel panel-availability" aria-labelledby="availability-title" data-availability={abbr}>
      <H id="availability-title">Montana is not covered</H>
      <p>Choose another state to see a published estimate.</p>
      {children}
    </section>
  );
  return (
    <section className="panel panel-availability" aria-labelledby="availability-title" data-availability={abbr}>
      <H id="availability-title">{name ? `${title}: ${page.charAt(0).toLowerCase()}${page.slice(1)} is not built for it` : `${title} is not a state on this site`}</H>
      <p>{page} is available for {andList(covered.map((c) => c.name))}.{name ? <> For {name}, see its statewide answer on the <a href={`${BASE}?state=${abbr}`}>3D map</a> and its row on the <a href={`${BASE}national/?show=${abbr}`}>national map</a>{stateData ? <>; <a href={`${BASE}states/`}>state data</a> has the states with a full data page</> : null}.</> : <> The current-law path for 49 states and DC is on the <a href={`${BASE}national/`}>national map</a>.</>}</p>
      <p>Open {page.charAt(0).toLowerCase()}{page.slice(1)} for{" "}
        {covered.map((c, i) => <span key={c.abbr}>{i > 0 ? (i === covered.length - 1 ? " or " : ", ") : ""}<a href={hrefFor(c.abbr)}>{c.name}</a></span>)}.
      </p>
      {children}
    </section>
  );
}
