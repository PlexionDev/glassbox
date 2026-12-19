/**
 * The bill files are snapshots. A hand check or unavailable session cannot
 * certify that the state has no new bills. Use civil dates in Eastern time so
 * crossing midnight UTC or a daylight-saving change does not add a day.
 */
export function readingStatus(
  verdict: string, checked: string | null, now = new Date(),
): { kind: "unavailable" | "undated" | "delayed" | "dated"; note: string } {
  if (verdict !== "read") return {
    kind: "unavailable", note: "No successful retrieval for this session is recorded here.",
  };
  const date = checked?.slice(0, 10);
  const stamp = Date.parse(`${date}T00:00:00Z`);
  const missing = { kind: "undated", note: "Check the legislative record for the latest filings." } as const;
  if (!date || !Number.isFinite(stamp) || new Date(stamp).toISOString().slice(0, 10) !== date) return missing;
  const parts = new Intl.DateTimeFormat("en-US", {
    year: "numeric", month: "2-digit", day: "2-digit", timeZone: "America/New_York",
  }).formatToParts(now);
  const value = (key: string) => Number(parts.find((x) => x.type === key)?.value);
  const days = (Date.UTC(value("year"), value("month") - 1, value("day")) - stamp) / 86_400_000;
  if (days < 0) return missing;
  return days > 1
    ? { kind: "delayed", note: `Last checked ${days} days ago. Later bills may be missing.` }
    : { kind: "dated", note: "" };
}
