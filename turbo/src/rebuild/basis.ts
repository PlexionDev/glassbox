/**
 * Builder economics rebuild, NEXT VERSION (docs/BUILDER-ECONOMICS-REBUILD.md Part 1; docs/BUILDER-ECONOMICS-R1.md §1 fix 1).
 * Not read by production or by freeze-3; a separate module beside turbo/src/options.ts, which stays unchanged.
 *
 * What:   One return basis for every path: the unlevered IRR of monthly cash flows, compared with the unlevered hurdle
 *         H = T0 + k (T − T0) + p. Land (or the owner's opportunity cost) at month 0, demolition when approval ends,
 *         hard, soft, fee and parking spend in equal monthly draws over construction, then either a sale or a
 *         stabilised NOI with a reversion. There are no interest lines anywhere: the Treasury enters once, inside H.
 *         Financing terms are feasibility gates (financing.ts) and enter H only through the product premium p.
 * Rules:  m = ln(IRR / H) for IRR > 0, otherwise no margin (the option is not pursued), as T1 (memo §0).
 *         Reversion: NOI of the month after the hold, × 12, capitalised at the type's hurdle H (judgment, R1 §2.3
 *         "reversion cap at rental hurdle yield"); with no rent growth the IRR then equals the development yield on
 *         cost adjusted for timing, the basis T1's rentals already used.
 */

export const BASIS = "unlevered_irr_monthly_flows" as const;

/** Monthly rate equivalent to an annual rate. */
export const monthly = (annual: number) => Math.pow(1 + annual, 1 / 12) - 1;

const pv = (flows: readonly number[], i: number) => {
  const k = 1 / (1 + i);
  let v = 0, df = 1;
  for (let t = 0; t < flows.length; t++) { v += flows[t]! * df; df *= k; }
  return v;
};

export function npv(flows: readonly number[], annual: number): number {
  return pv(flows, monthly(annual));
}

/** Unlevered IRR, annualised as (1 + i)^12 − 1; null when the flows have no sign change in [−99%, +100%] a month. */
export function irr(flows: readonly number[]): number | null {
  const f = (i: number) => pv(flows, i);
  let lo = -0.99, hi = 1;
  let flo = f(lo);
  if (!(flo * f(hi) <= 0)) return null;
  for (let k = 0; k < 64; k++) { // bracket width 1.99 / 2^64: far below 1e-12 a month
    const mid = (lo + hi) / 2, fm = f(mid);
    if (flo * fm <= 0) hi = mid; else { lo = mid; flo = fm; }
  }
  return Math.pow(1 + (lo + hi) / 2, 12) - 1;
}

/** H = T0 + k (T − T0) + p (memo §4); the premium p carries market, construction, exit and effort, never financing cost. */
export function hurdle(p: number, d: { treasury: number; treasury0: number; k: number }): number {
  return d.treasury0 + d.k * (d.treasury - d.treasury0) + p;
}

export function margin(R: number | null, H: number): number | null {
  return R !== null && R > 0 && H > 0 ? Math.log(R / H) : null;
}

export interface Schedule { approval: number; construction: number; sale: number }
/** Whole months, as the P1 trace (docs/P1-TRACE-AUDIT.md §2): approval 2.5 → 3. */
export const schedule = (approval: number, construction: number, sale: number): Schedule =>
  ({ approval: Math.round(approval), construction: Math.max(1, Math.round(construction)), sale: Math.round(sale) });

export interface DevCost { land: number; demolition: number; spend: number }

/** Development outflows: land at month 0, demolition when approval ends, spend in equal draws over construction. */
export function devFlows(c: DevCost, s: Schedule, length: number): number[] {
  const f: number[] = Array(length).fill(0);
  f[0]! -= c.land;
  f[s.approval]! -= c.demolition;
  for (let t = 0; t < s.construction; t++) f[s.approval + t]! -= c.spend / s.construction;
  return f;
}

/** A sale: development flows, then the revenue at approval + construction + sale months. */
export function saleFlows(c: DevCost, s: Schedule, revenue: number): number[] {
  const n = s.approval + s.construction + s.sale;
  const f = devFlows(c, s, n + 1);
  f[n]! += revenue;
  return f;
}

/** A hold: development flows, NOI monthly from completion for `holdYears`, and a reversion of the NOI at the end of the
 *  hold capitalised at `capRate`. `noiAt(age)` gives the yearly NOI at an age in years since completion (D-311: the
 *  new-unit rent ages along the release's year-built gradient); `growth` is nominal rent growth, 0 for every type
 *  because the hurdles are on the yield basis (D-311, rb_rent_growth). */
export function holdFlows(c: DevCost, s: Schedule, noiAt: number | ((age: number) => number), holdYears: number, growth: number, capRate: number): number[] {
  const at = typeof noiAt === "number" ? () => noiAt : noiAt;
  const start = s.approval + s.construction, months = Math.round(holdYears * 12);
  const f = devFlows(c, s, start + months + 1);
  for (let t = 1; t <= months; t++) f[start + t]! += (at((t - 1) / 12) / 12) * Math.pow(1 + growth, (t - 1) / 12);
  f[start + months]! += (at(months / 12) * Math.pow(1 + growth, months / 12)) / capRate;
  return f;
}

/** Residual land value at the hurdle: the land price that makes NPV at H zero (land enters at month 0). */
export function residualLand(flowsWithoutLand: readonly number[], H: number): number {
  return npv(flowsWithoutLand, H);
}
