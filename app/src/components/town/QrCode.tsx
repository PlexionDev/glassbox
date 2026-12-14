/** The town page's QR code (D-540), drawn on this device from lib/town/qr.ts: no outside service sees the address. */
import { useMemo } from "react";
import { makeQr, qrPath } from "../../../lib/town/qr.ts";

export function QrCode({ text, label }: { text: string; label: string }) {
  const q = useMemo(() => makeQr(text), [text]);
  const n = q.size + 8;
  return (
    <svg className="town-qr" viewBox={`0 0 ${n} ${n}`} role="img" aria-label={label} shapeRendering="crispEdges" data-qr-version={q.version}>
      <rect x="0" y="0" width={n} height={n} className="town-qr-bg" />
      <path d={qrPath(q)} className="town-qr-dark" />
    </svg>
  );
}
