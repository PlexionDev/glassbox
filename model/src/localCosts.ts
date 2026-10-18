/**
 * Local property tax and homeowners insurance in the pencil test (E-136, D-176; D-136 one mechanism, partial pooling).
 *
 * What:   (1) Each county's effective property-tax rate = ACS median real estate taxes paid ÷ ACS median home value
 *             (owner-occupied homes, B25103 ÷ B25077), partially pooled on the log scale toward its state and density
 *             class (rural / suburban / urban, the class every scenario uses):
 *               y_c = ln(taxes ÷ value), v_c = (se_taxes ÷ taxes)² + (se_value ÷ value)², se = MOE ÷ 1.645;
 *               prior m_c = (Σ_cell′ y + K0 · m_state′) ÷ (n_cell′ + K0), m_state′ = (Σ_state′ y + K0 · m_nation) ÷ (n_state′ + K0),
 *               m_nation′ the mean over all other counties; the primes leave county c out (its own estimate never
 *               sets its prior);
 *               τ² = max(floor, mean over counties of (y_c − m_c)² − v_c) (method of moments);
 *               rate_c = exp(m_c + w_c (y_c − m_c)), w_c = τ² ÷ (τ² + v_c).
 *             A county without taxes or value takes its prior (w = 0); a county whose taxes are top-coded (ACS
 *             "10,000+") takes the larger of its shrunk rate and its prior (its own rate is a lower bound).
 *         (2) Rental side: the operating share (opex_vacancy_share) already covers an average tax; the local difference
 *             Δτ = rate_c − ptax_reference_rate is charged on the home's capitalised value V = NOI ÷ k (k = the pencil's
 *             own required return), so NOI = (net rent − extra insurance) × k ÷ (k + Δτ) (`taxCapitalisationFactor`).
 *         (3) Buyer side: the full rate enters the monthly carrying cost of the value gap's affordability cap and lenses
 *             (valueGap.ts affordablePrice), with homeowners insurance brought to 2024 dollars below.
 *         (4) Insurance trend: Treasury FIO's 2022 county premiums × the state's 2022→2024 growth in owners' insurance
 *             (ACS 1-year PUMS, pooled across states; pipeline/insurance_trend.py, assumptions/insurance_trend.json); per
 *             draw exp(mean + sd · z), z = ins_trend_z shared by every state. A county missing from Treasury's table
 *             takes its state's owner-weighted mean premium (then the national mean).
 * Why:    Paul (2026-10-18): county effective tax rates in the pencil test on the rental and buyer sides, and
 *         homeowners insurance brought forward from 2022 with a sourced trend; the pooling audit flagged the flat 0.012
 *         fallback and the $1,900 national fallback.
 * As of:  a past-date run pools its own (real-time) ACS release; the insurance trend is not applied (the 2022 premiums
 *         are already a post-cutoff stand-in, and a trend measured after the cutoff would move them further from the date).
 */

export type TaxClass = "rural" | "suburban" | "urban";

export interface TaxRow {
  geoid: string;
  cls: TaxClass;
  taxes: number | null;
  taxesMoe: number | null;
  value: number | null;
  valueMoe: number | null;
}

export interface TaxSettings {
  /** Pseudo-counties pulling a state-and-class cell toward its state, and a state toward the nation. */
  k0: number;
  /** Smallest between-county variance of log rates within a cell. */
  tau2Floor: number;
  /** ACS top-code of median real estate taxes (the published "10,000+" is stored as 10,001). */
  topCode: number;
}

export interface PooledTax {
  rate: number;
  /** Own effective rate (taxes ÷ value), null when either is missing. */
  own: number | null;
  prior: number;
  weight: number;
  topCoded: boolean;
}

export interface TaxPool {
  rates: Map<string, PooledTax>;
  tau2: number;
  counties: number;
}

const Z90 = 1.645;

export function poolTaxRates(rows: readonly TaxRow[], s: TaxSettings): TaxPool {
  if (!(s.k0 >= 0) || !(s.tau2Floor >= 0)) throw new Error("poolTaxRates: k0 and tau2Floor must be non-negative");
  type Obs = { r: TaxRow; state: string; y: number | null; v: number; top: boolean };
  const obs: Obs[] = rows.map((r) => {
    const ok = r.taxes != null && r.value != null && r.taxes > 0 && r.value > 0;
    const rel = (x: number | null, m: number | null) => (x != null && m != null && x > 0 ? m / Z90 / x : NaN);
    const v = rel(r.taxes, r.taxesMoe) ** 2 + rel(r.value, r.valueMoe) ** 2;
    return { r, state: r.geoid.slice(0, 2), y: ok ? Math.log(r.taxes! / r.value!) : null, v, top: ok && r.taxes! >= s.topCode };
  });
  // A county whose margins are missing takes the median sampling variance of its state (else of all counties).
  const med = (xs: number[]) => { const a = xs.filter(Number.isFinite).sort((p, q) => p - q); return a.length ? a[Math.floor(a.length / 2)]! : 0; };
  const vAll = med(obs.map((o) => o.v));
  const vState = new Map([...Map.groupBy(obs, (o) => o.state)].map(([k, os]) => [k, med(os.map((o) => o.v))]));
  for (const o of obs) if (!Number.isFinite(o.v)) o.v = vState.get(o.state) || vAll;
  // Sums for leave-one-out means (top-coded counties are lower bounds and stay out of every mean).
  const used = obs.filter((o) => o.y != null && !o.top);
  if (!used.length) throw new Error("poolTaxRates: no county with taxes and value");
  const sum = (os: Obs[]) => ({ n: os.length, s: os.reduce((t, o) => t + o.y!, 0) });
  const nation = sum(used);
  const byState = new Map([...Map.groupBy(used, (o) => o.state)].map(([k, os]) => [k, sum(os)]));
  const byCell = new Map([...Map.groupBy(used, (o) => `${o.state}|${o.r.cls}`)].map(([k, os]) => [k, sum(os)]));
  const priorOf = (o: Obs) => {
    const self = o.y != null && !o.top ? 1 : 0;
    const mNation = nation.n - self > 0 ? (nation.s - self * o.y!) / (nation.n - self) : nation.s / nation.n;
    const st = byState.get(o.state) ?? { n: 0, s: 0 }, ce = byCell.get(`${o.state}|${o.r.cls}`) ?? { n: 0, s: 0 };
    const mState = st.n - self + s.k0 > 0 ? (st.s - self * (o.y ?? 0) + s.k0 * mNation) / (st.n - self + s.k0) : mNation;
    const nCell = ce.n - self;
    return nCell + s.k0 > 0 ? (ce.s - self * (o.y ?? 0) + s.k0 * mState) / (nCell + s.k0) : mState;
  };
  const priors = new Map(obs.map((o) => [o.r.geoid, priorOf(o)]));
  const resid = used.map((o) => (o.y! - priors.get(o.r.geoid)!) ** 2 - o.v);
  const tau2 = Math.max(s.tau2Floor, resid.reduce((t, x) => t + x, 0) / resid.length);
  const rates = new Map<string, PooledTax>();
  for (const o of obs) {
    const m = priors.get(o.r.geoid)!;
    const w = o.y == null ? 0 : tau2 / (tau2 + o.v);
    let y = o.y == null ? m : m + w * (o.y - m);
    if (o.top) y = Math.max(y, m);
    rates.set(o.r.geoid, { rate: Math.exp(y), own: o.y == null ? null : Math.exp(o.y), prior: Math.exp(m), weight: w, topCoded: o.top });
  }
  return { rates, tau2, counties: obs.length };
}

/**
 * NOI multiplier for a local tax rate Δτ above (or below) the reference the operating share covers, charged on the
 * capitalised value NOI ÷ k: NOI = N × k ÷ (k + Δτ). Monotone: higher Δτ lowers NOI; 1 at Δτ = 0. The pencil's
 * yield ÷ required return then falls with k as before (ln(y ÷ k) = const − ln(k + Δτ)).
 */
export function taxCapitalisationFactor(excess: number, requiredReturn: number): number {
  if (excess === 0) return 1;
  const k = Math.max(requiredReturn, 1e-6);
  return k / Math.max(k + excess, 0.25 * k);
}

/** One state's (or the nation's) pooled log growth of homeowners premiums from 2022 to 2024. */
export interface TrendCell { mean: number; sd: number }
export interface InsuranceTrend {
  from_year: number;
  to_year: number;
  national: TrendCell;
  states: Record<string, TrendCell>;
}

/** The trend for a state (the national trend for a state missing from the table). */
export function stateTrend(t: InsuranceTrend, stateFips: string): TrendCell {
  return t.states[stateFips] ?? t.national;
}

/** Growth factor per draw: exp(mean + sd × z). */
export function trendDraws(c: TrendCell, z: Float64Array): Float64Array {
  return Float64Array.from(z, (x) => Math.exp(c.mean + c.sd * x));
}

/** Owner-weighted mean 2022 premium per state from Treasury's county rows (the fallback for a county Treasury lacks). */
export function statePremiums(rows: readonly { geoid: string; premium: number | null; weight: number | null }[]): Map<string, number> {
  const acc = new Map<string, { s: number; w: number }>();
  for (const r of rows) {
    if (r.geoid === "00000" || r.geoid.length !== 5 || !(r.premium! > 0) || !(r.weight! > 0)) continue;
    const a = acc.get(r.geoid.slice(0, 2)) ?? { s: 0, w: 0 };
    a.s += r.premium! * r.weight!; a.w += r.weight!;
    acc.set(r.geoid.slice(0, 2), a);
  }
  return new Map([...acc].map(([k, a]) => [k, a.s / a.w]));
}
