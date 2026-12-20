/** Orientation only. All anchors come from the loaded public boundary files.
 * County names describe geography even when the shaded areas are districts.
 * Keep every label out of the pointer and keyboard paths. */
import { useEffect, useMemo, useRef } from "react";
import { createPortal } from "react-dom";
import type { Map as MlMap } from "maplibre-gl";

type Point = { lon: number; lat: number; km2: number };
type Label = { point: Point; name: string; pin: boolean };
type Box = { x: number; y: number; w: number; h: number };
// Give priority to familiar reference counties in the opening Pennsylvania view.
const reference = ["42003", "42101", "42049", "42043", "42027", "42069", "42081", "42013", "42077", "42121"];

export function MapGuide({ map, counties, points, selection, padding }: {
  map: MlMap;
  counties: { properties: Record<string, unknown> }[];
  points: Map<string, Point>;
  selection: { point: Point; name: string } | null;
  padding: (el: HTMLElement) => { top: number; bottom: number; left: number; right: number };
}) {
  const root = useRef<HTMLDivElement>(null);
  const labels = useMemo(() => {
    const items = counties.flatMap(({ properties: { id, name } }) => {
      const point = points.get(String(id));
      if (typeof name !== "string" || !name || !point) return [];
      const rank = reference.indexOf(String(id));
      return [{ point, name: name.replace(/ County$/, " Co."), pin: false, rank: rank < 0 ? reference.length : rank }];
    }).sort((a,b) => a.rank - b.rank || b.point.km2 - a.point.km2);
    const result: Label[] = items;
    return selection ? [{ ...selection, pin: true }, ...result] : result;
  }, [counties, points, selection?.point, selection?.name]);

  useEffect(() => {
    const host = map.getContainer(), layer = root.current;
    if (!layer) return;
    const nodes = Array.from(layer.children) as HTMLElement[];
    let frame = 0;
    const draw = () => {
      frame = 0;
      if (!host.isConnected) return;
      const pad = padding(host);
      const left = 14, right = host.clientWidth - pad.right + (pad.right > 40 ? 26 : 0);
      const top = pad.top - 13, bottom = host.clientHeight - pad.bottom + 10;
      const crowded = right - left < 550;
      const limit = crowded ? 3 : map.getZoom() < 8 ? 7 : 10;
      const occupied: Box[] = [];
      for (let i = 0; i < nodes.length; i++) {
        const node = nodes[i]!, { point, pin, name } = labels[i]!;
        if (!pin && (occupied.length >= limit || map.getZoom() < 4)) {
          if (!node.hidden) node.hidden = true;
          continue;
        }
        const p = map.project([point.lon, point.lat]);
        const w = pin ? Math.min(244, name.length * 7 + 34) : name.length * 7 + 4;
        const h = pin ? 34 : 18;
        const x = Math.round(p.x), y = Math.round(p.y);
        const px = pin ? Math.max(left + w/2, Math.min(right - w/2, x)) : x;
        const below = pin && y - 55 < top;
        const py = pin ? y + (below ? 38 : -38) : y;
        const gap = crowded ? 14 : 34;
        const hidden = !Number.isFinite(x + y) || x < left || x > right || y < top || y > bottom ||
          px - w/2 < left || px + w/2 > right || py - h/2 < top || py + h/2 > bottom ||
          occupied.some(b => Math.abs(b.x - px) < (b.w + w)/2 + gap && Math.abs(b.y - py) < (b.h + h)/2 + gap);
        if (node.hidden !== hidden) node.hidden = hidden;
        if (hidden) continue;
        occupied.push({ x: px, y: py, w, h });
        node.style.transform = `translate3d(${x}px,${y}px,0)`;
        if (pin) {
          node.style.setProperty("--dx", `${px - x}px`);
          node.style.setProperty("--dy", `${py - y}px`);
          node.dataset.below = String(below);
          occupied.push({ x, y, w: 58, h: 40 });
        }
      }
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(draw); };
    const resize = new ResizeObserver(schedule);
    for (const node of host.parentElement?.querySelectorAll<HTMLElement>(".hero-panel,.hero-map-tools,.hero-dock") ?? []) resize.observe(node);
    map.on("move", schedule);
    map.on("idle", schedule);
    map.on("resize", schedule);
    schedule();
    return () => {
      resize.disconnect();
      cancelAnimationFrame(frame);
      map.off("move", schedule);
      map.off("idle", schedule);
      map.off("resize", schedule);
    };
  }, [map, labels, padding]);

  return createPortal(<div ref={root} className="map-guide" aria-hidden="true">
    {labels.map(({ name, pin }, i) => <span key={i} hidden className={pin ? "map-guide-pin" : "map-guide-county"}>
      <span>{name}</span>
    </span>)}
  </div>, map.getContainer());
}
