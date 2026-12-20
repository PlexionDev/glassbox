/** Illustrative cash-flow and participation arithmetic only. Neither writes to the permit model. */
export const projectFields = {
  budget: ["Build cost per home ($)", 1, 100_000_000, "180000"],
  rate: ["Annual interest (%)", 0, 100, "6.5"],
  delay: ["Delay (months)", 0, 120, "0"],
  rent: ["Rent collected per month ($)", 0, 1_000_000, "1500"],
  expenses: ["Monthly expenses ($)", 0, 1_000_000, "450"],
  share: ["Cost borrowed (%)", 0, 100, "80"],
  term: ["Loan term (years)", 1, 50, "30"],
  sites: ["Available sites", 0, 100_000_000, "100000"],
  homes: ["Added homes per permit", 1, 10_000, "2"],
  success: ["Applications permitted (%)", 0, 100, "80"],
} as const;

export type ProjectKey = keyof typeof projectFields;
export const whole = (field: ProjectKey) => ["sites", "homes", "delay", "term"].includes(field);

/** Empty and partial inputs must not silently revert to the default. */
export function readProject(field: ProjectKey, raw: string): number | null {
  const text = raw.trim();
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?$/.test(text)) return null;
  const [, min, max] = projectFields[field];
  const value = Number(text.replaceAll(",", ""));
  return value >= min && value <= max && (!whole(field) || Number.isInteger(value)) ? value : null;
}

type ProjectInputs = Readonly<Record<ProjectKey, string>>;
export type ProjectEdits = Partial<ProjectInputs>;

export function projectInputs(isAdu: boolean, fitLots: number | undefined, edits: ProjectEdits): ProjectInputs {
  const defaults: Record<string, string> = Object.fromEntries(Object.entries(projectFields).map(([k, def]) => [k, def[3]]));
  if (isAdu && fitLots !== undefined) defaults.sites = String(fitLots);
  return { ...defaults, ...edits, ...(isAdu ? { homes: "1" } : {}) } as ProjectInputs;
}

export function cashFlow(input: ProjectInputs, costShock: boolean, rateShock: boolean) {
  const budget = readProject("budget", input.budget);
  const baseRate = readProject("rate", input.rate);
  const delay = readProject("delay", input.delay);
  const rent = readProject("rent", input.rent);
  const expenses = readProject("expenses", input.expenses);
  const share = readProject("share", input.share);
  const term = readProject("term", input.term);
  if (budget === null || baseRate === null || delay === null || rent === null ||
      expenses === null || share === null || term === null) return null;

  const annual = rateShock ? 8 : baseRate;
  const cost = costShock ? budget * 1.15 : budget;
  const borrowed = cost * (share / 100);
  const monthly = annual / 1200;
  // Delay is a separate period before amortization. No payments during the delay.
  const carry = borrowed * monthly * delay;
  const months = term * 12;
  const paymentFactor = monthly === 0 ? 1 / months
    : monthly / -Math.expm1(-months * Math.log1p(monthly));
  const payment = (borrowed + carry) * paymentFactor;
  const breakEven = payment + expenses;
  return { annual, cost, borrowed, carry, payment, expenses, breakEven, surplus: rent - breakEven };
}

/** Keep percentages in hundredths for the ceiling so exact integer thresholds stay exact. */
export function participation(input: ProjectInputs, target: number) {
  const sites = readProject("sites", input.sites);
  const homes = readProject("homes", input.homes);
  const success = readProject("success", input.success);
  if (sites === null || homes === null || success === null ||
      !Number.isSafeInteger(target) || target < 0 || !Number.isSafeInteger(target * 10_000)) return null;
  const permits = Math.ceil(target / homes);
  const basisPoints = Math.round(success * 100);
  const applications = permits === 0 ? 0 : basisPoints === 0 ? null : Math.ceil(permits * 10_000 / basisPoints);
  const requiredPct = applications === null || sites === 0 ? null : 100 * applications / sites;
  return { permits, applications, requiredPct, possible: applications !== null && applications <= sites };
}
