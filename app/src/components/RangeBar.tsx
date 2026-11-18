import { formatCount } from "../../lib/stats.ts";

/** 80% range as a line and the median as a tick, on a 0..max scale, with a zero line at the left (D-429). */
export function RangeBar({ lo, mid, hi, max, wide = false }: { lo: number; mid: number; hi: number; max: number; wide?: boolean }) {
  const x = (v: number) => (Math.max(0, v) / Math.max(1, max)) * 100;
  return (
    <svg viewBox="0 0 100 10" preserveAspectRatio="none" className={wide ? "range-bar-wide" : "range-bar"} role="img" aria-label={`80% range ${formatCount(lo)} to ${formatCount(hi)}, median ${formatCount(mid)}`}>
      <line className="range-zero" data-zero="1" x1={x(0)} x2={x(0)} y1="0" y2="10" vectorEffect="non-scaling-stroke" />
      <line x1={x(lo)} x2={x(hi)} y1="5" y2="5" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />
      <line x1={x(mid)} x2={x(mid)} y1="1" y2="9" stroke="currentColor" strokeWidth="4" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
