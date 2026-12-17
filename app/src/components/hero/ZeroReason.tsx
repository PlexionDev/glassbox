/**
 * Front lane (judging panel: about 20 Philadelphia districts show 0 under HB 2186 with no reason). For an area whose
 * middle estimate is 0, one line with the reason the committed funnel gives for it (bundles/pa/funnel_geo/<level>/<id>
 * .json, the bill's official setting): no eligible lots, no room on them, or lots that fit while the share likely to
 * build in five years rounds the middle to 0. Nothing is computed beyond reading those figures; no file, no line.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../../lib/loader.ts";

import { zeroReason, type Official } from "./zeroReason.ts";

const KIND: Record<string, string> = { counties: "county", house: "house", senate: "senate" };

export function ZeroReason({ state, level, id, bill, billName }: { state: string; level: string; id: string; bill: string; billName: string }) {
  const [line, setLine] = useState<string | null>(null);
  useEffect(() => {
    setLine(null);
    if (state !== "PA" || !KIND[level]) return;
    let live = true;
    fetchReader(`${import.meta.env.BASE_URL}bundles/pa/funnel_geo/${KIND[level]}`).json(`${id}.json`)
      .then((x) => { const o = (x as { bills?: Record<string, { settings?: { official?: Official } }> }).bills?.[bill]?.settings?.official; if (live) setLine(zeroReason(o, billName, level === "counties" ? id : undefined)); })
      .catch(() => live && setLine(null));
    return () => { live = false; };
  }, [state, level, id, bill, billName]);
  return line ? <p className="hero-area-why" data-zero-reason="1">{line}</p> : null;
}
