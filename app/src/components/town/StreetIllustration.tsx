/**
 * A simple drawing of one street (D-540): the kinds of homes a bill allows, beside a house that is there today. It is
 * an illustration, labelled as one in the drawing and in its caption, and never a picture of a real property: the
 * shapes are fixed and the same for every town. Numbers in the drawing match the list under it.
 */
import { useId } from "react";
import type { TownView } from "../../../lib/town/text.ts";

type Kind = "adu" | "middle";

function House({ x, w = 64, h = 46, floors = 1, doors = 1, ground = 150 }: { x: number; w?: number; h?: number; floors?: number; doors?: number; ground?: number }) {
  const top = ground - h;
  const roof = `${x - 4},${top} ${x + w / 2},${top - 24} ${x + w + 4},${top}`;
  const winRows = Array.from({ length: floors }, (_, r) => top + 8 + r * (h / floors));
  return (
    <g className="street-house">
      <rect x={x} y={top} width={w} height={h} className="street-wall" />
      <polygon points={roof} className="street-roof" />
      {winRows.map((wy, r) => [0.18, 0.62].map((fx, i) => <rect key={`${r}-${i}`} x={x + w * fx} y={wy} width={w * 0.2} height={9} className="street-window" />))}
      {Array.from({ length: doors }, (_, i) => <rect key={i} x={x + (w / (doors + 1)) * (i + 1) - 5} y={ground - 16} width={10} height={16} className="street-door" />)}
    </g>
  );
}
const Tag = ({ x, y, n }: { x: number; y: number; n: number }) => (
  <g className="street-tag" aria-hidden="true">
    <circle cx={x} cy={y} r={9} />
    <text x={x} y={y + 4} textAnchor="middle">{n}</text>
  </g>
);

export function StreetIllustration({ kind, view }: { kind: Kind; view: TownView }) {
  const p = view.illustration.parts;
  const items = kind === "adu" ? [p.house, p.cottage, p.garage, p.addition] : [p.house, p.duplex, p.fourplex];
  const uid = useId();
  const titleId = `street-title-${uid}`;
  const descId = `street-desc-${uid}`;
  const W = kind === "adu" ? 480 : 360;
  return (
    <figure className="street" data-illustration="true">
      <svg viewBox={`0 0 ${W} 200`} role="img" aria-labelledby={`${titleId} ${descId}`} className="street-svg">
        <title id={titleId}>{view.illustration.heading}</title>
        <desc id={descId}>{`${view.illustration.caption} ${items.map((t, i) => `${i + 1}: ${t}.`).join(" ")}`}</desc>
        <rect x="0" y="0" width={W} height="200" className="street-sky" />
        <rect x="0" y="150" width={W} height="22" className="street-lawn" />
        <rect x="0" y="172" width={W} height="28" className="street-road" />
        <line x1="0" y1="186" x2={W} y2="186" className="street-road-line" />
        {(kind === "adu" ? [120, 240, 360] : [120, 240]).map((x) => <line key={x} x1={x} y1="96" x2={x} y2="172" className="street-lot-line" />)}
        {kind === "adu" ? (
          <>
            <House x={28} />
            <Tag x={60} y={64} n={1} />
            {/* lot 2: a cottage in the back yard, drawn smaller and higher so it reads as behind the house */}
            <g className="street-new"><House x={198} w={30} h={22} ground={132} /></g>
            <House x={132} w={54} />
            <Tag x={213} y={72} n={2} />
            {/* lot 3: the house's garage made into a home */}
            <House x={250} w={56} />
            <g className="street-new">
              <rect x={306} y={122} width={34} height={28} className="street-wall" />
              <rect x={312} y={128} width={22} height={9} className="street-window" />
              <rect x={318} y={139} width={10} height={11} className="street-door" />
            </g>
            <Tag x={323} y={110} n={3} />
            {/* lot 4: a small home added to the side of the house */}
            <House x={372} w={56} />
            <g className="street-new">
              <rect x={428} y={118} width={36} height={32} className="street-wall" />
              <polygon points="426,118 446,104 466,118" className="street-roof" />
              <rect x={434} y={124} width={10} height={9} className="street-window" />
              <rect x={449} y={134} width={10} height={16} className="street-door" />
            </g>
            <Tag x={446} y={90} n={4} />
          </>
        ) : (
          <>
            <House x={28} />
            <Tag x={60} y={64} n={1} />
            <g className="street-new"><House x={134} w={84} doors={2} /></g>
            <Tag x={176} y={64} n={2} />
            <g className="street-new"><House x={250} w={92} h={70} floors={2} doors={2} /></g>
            <Tag x={296} y={40} n={3} />
          </>
        )}
        <g className="street-badge" aria-hidden="true">
          <rect x="6" y="6" width="96" height="20" rx="4" />
          <text x="54" y="20" textAnchor="middle">{view.lang === "en" ? "DRAWING ONLY" : "SOLO DIBUJO"}</text>
        </g>
      </svg>
      <ol className="street-key">{items.map((t, i) => <li key={i} className={i === 0 ? "street-key-today" : "street-key-new"}>{t}</li>)}</ol>
      <figcaption className="street-caption">{view.illustration.caption}</figcaption>
    </figure>
  );
}
