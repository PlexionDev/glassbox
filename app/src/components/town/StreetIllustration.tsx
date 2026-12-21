import type { TownView } from "../../../lib/town/text.ts";

type Form = "house" | "cottage" | "garage" | "addition" | "duplex" | "fourplex";

// All lots use the same oblique projection. x follows the curb, y goes back into the lot.
const at = (x: number, y: number) => `translate(${x + .72 * y} ${x * .4 - .56 * y})`;
const plan = "matrix(1 .4 .72 -.56 0 0)";
const front = "matrix(1 .4 0 1 0 0)";
const side = "matrix(.72 -.56 0 1 0 0)";

function Tree({ x, y, size }: { x: number; y: number; size: number }) {
  return <g transform={`${at(x,y)} scale(${size})`}>
    <ellipse cx="9" cy="0" rx="15" ry="6" fill="var(--lot-shade)" opacity=".6"/>
    <path d="M-1 0L0 -28L1 0ZM0 -8L-8 -20L0 -12L8 -22Z" fill="var(--lot-bark)" />
    <path fill="var(--lot-tree)" d="M-5 -12Q-15 -12 -14 -23Q-18 -30 -11 -36Q-10 -45 -4 -44Q2 -51 9 -41Q15 -40 14 -32Q21 -22 13 -18Q11 -9 -5 -12"/>
    <path fill="var(--lot-leaf)" d="M-11 -16Q-17 -20 -14 -25Q-19 -30 -11 -36Q-11 -43 -4 -44Q1 -51 7 -41Q11 -32 5 -31Q11 -25 2 -21Q0 -14 -11 -16"/>
    <path d="M-11 -26L-2 -24L-6 -35M-2 -24L6 -36M0 -13L-2 -24M0 -17L10 -24" fill="none" stroke="var(--lot-tree)" strokeWidth=".85"/>
  </g>;
}

function Window({ x, y, wide = false }: { x: number; y: number; wide?: boolean }) {
  return <g transform={`translate(${x} ${y}) scale(${wide ? 1.7 : 1} 1)`}>
    <rect x="-5" y="-12" width="10" height="13" fill="var(--lot-trim)" stroke="var(--lot-line)" strokeWidth=".5"/>
    <path fill="var(--lot-glass)" d="M-4 -11H4V0H-4Z"/>
    <path fill="none" stroke="var(--lot-trim)" strokeWidth=".7" d="M0 -11V0M-4 -6H4M-6 1H6"/>
  </g>;
}

function Building({ x, y, w, depth, levels, feature = false, units = 1, flat = false }: {
  x: number; y: number; w: number; depth: number; levels: number; feature?: boolean; units?: number; flat?: boolean;
}) {
  const h = levels * 24 + 3, peak = flat ? 0 : w * .33;
  const doors = units > 1 ? [w * .39, w * .61] : [w * .27];
  const bays = units > 1 ? [w * .15, w * .85] : [w * .7];
  return <g transform={at(x,y)} className={feature ? "lot-new" : undefined}>
    <g transform={`${at(w,0)} ${side}`}>
      <rect y={-h} width={depth} height={h} fill="var(--lot-side)" stroke="var(--lot-line)" strokeWidth=".65"/>
      {Array.from({length: levels}, (_,i) => [.25,.74].map(k => <Window key={i+k} x={k*depth} y={-7-i*24}/>))}
      <path d={`M0 -2H${depth}M0 ${-h+2}H${depth}`} stroke="var(--lot-line)" opacity=".4" strokeWidth="2"/>
    </g>
    <g transform={front}>
      <path d={`M0 0V${-h}L${w/2} ${-h-peak}L${w} ${-h}V0Z`} stroke="var(--lot-line)" strokeWidth=".7" fill="var(--lot-wall)"/>
      {Array.from({length: levels*6}, (_,i)=><path key={i} d={`M0 ${-4*i-3}H${w}`} stroke="var(--lot-line)" opacity=".26" strokeWidth=".45"/>)}
      {!flat && <path d={`M${w/2-3} ${-h-peak*.36}h6m-6 2h6m-6 2h6`} stroke="var(--lot-line)" strokeWidth=".85"/>}
      {doors.map(d=><g key={d} transform={`translate(${d} 0)`}>
        <rect x="-5" y="-19" width="10" height="19" fill="var(--lot-door)" stroke="var(--lot-trim)" strokeWidth="1.4"/>
        <path d="M-3 -16H3V-9H-3Z" fill="var(--lot-glass)"/><circle cx="3" cy="-7" r=".85" fill="var(--lot-trim)"/>
      </g>)}
      {bays.map(b=><Window key={b} x={b} y={-6} wide={units===1}/>)}
      {levels>1 && (units>1 ? [.15,.39,.61,.85] : [.24,.7]).map(k=><Window key={k} x={k*w} y={-31} wide={units===1}/>)}
    </g>
    <g transform={`translate(0 ${-h})`}>
      <path d={`M-3 0l${.72*(depth+5)} ${-.56*(depth+5)}l${w/2+2} ${.4*(w/2+2)-peak}l${w/2+2} ${.4*(w/2+2)+peak}l${-.72*(depth+5)} ${.56*(depth+5)}L${w/2-1} ${.4*(w/2+2)-peak}Z`} fill="var(--lot-roof)" stroke="var(--lot-line)" strokeWidth=".8"/>
      {!flat && <g transform={`translate(${w/2-1} ${.4*(w/2+2)-peak})`}>
        <path d={`M0 0l${.72*(depth+5)} ${-.56*(depth+5)}`} stroke="var(--lot-trim)" strokeWidth="1"/>
        {Array.from({length:Math.floor(depth/6)},(_,i)=><path key={i} transform={at(0,5+i*6)} d={`M0 0l${w/2+2} ${.4*(w/2+2)+peak}`} stroke="var(--lot-trim)" opacity=".26" strokeWidth=".7"/>)}
      </g>}
      <path d={`M-3 0l${w/2+2} ${.4*(w/2+2)-peak}l${w/2+2} ${.4*(w/2+2)+peak}`} stroke="var(--lot-trim)" strokeWidth="2.2" fill="none"/>
    </g>
    <path transform={plan} d={`M${doors[0]!-7} 0v-5h${units>1 ? w*.22+14 : 14}v5Z`} fill="var(--lot-paving)" stroke="var(--lot-line)" strokeWidth=".6"/>
  </g>;
}

function Lot({form}: {form:Form}) {
  const multi = form==="duplex" || form==="fourplex";
  const walk = multi ? 52 : 21;
  return <svg className="street-svg" viewBox="0 0 240 209" aria-hidden="true" strokeLinejoin="round">
    <g transform="translate(8 144)">
      <path d="M0 0l116 46.4l104 -80.88v4L116 50.4L0 4Z" fill="var(--lot-edge)"/>
      <g transform={plan}>
        <rect width="116" height="144" fill="var(--lot-yard)" stroke="var(--lot-edge)" strokeWidth=".7"/>
        <path d="M0 0H116V11H0Z" fill="var(--lot-paving)"/>
        <path d="M0 11H116M0 1H116" stroke="var(--lot-line)" strokeWidth=".6"/>
        {Array.from({length:8},(_,i)=><path key={i} d={`M${i*15} 1v10`} stroke="var(--lot-line)" opacity=".45" strokeWidth=".55"/>)}
        <rect x={walk} y="11" width="11" height="35" fill="var(--lot-paving)"/>
        <path d="M4 35V140H112V71" fill="none" stroke="var(--lot-hedge)" strokeWidth="6"/>
        <path d="M4 35V140H112V71" fill="none" stroke="var(--lot-leaf)" strokeWidth="3" strokeDasharray="5 1"/>
        <path d={multi ? "M17 39H93L111 64V115H51Z" : "M13 35H63L85 56V109H44Z"} fill="var(--lot-shade)"/>
        {form==="cottage" && <path d="M95 11V88H74V102" fill="none" stroke="var(--lot-paving)" strokeWidth="8"/>}
        {form==="garage" && <path d="M71 11H107V50H71Z" fill="var(--lot-paving)" stroke="var(--lot-edge)" strokeWidth=".6"/>}
        {form==="addition" && <path d="M70 11H81V32H70Z" fill="var(--lot-paving)"/>}
      </g>
      <Tree x={16} y={121} size={1.15}/>
      <Tree x={38} y={129} size={.75}/>
      {form==="cottage" ? <Building x={64} y={98} w={38} depth={32} levels={1} feature/> : <Tree x={93} y={114} size={1.06}/>}
      {multi ? <Building x={18} y={39} w={78} depth={53} levels={form==="duplex"?1:2} units={form==="duplex"?2:4} feature/> :
        <Building x={13} y={35} w={50} depth={51} levels={2}/>}
      {form==="garage" && <Building x={73} y={46} w={33} depth={39} levels={1} feature flat/>}
      {form==="addition" && <Building x={63} y={31} w={39} depth={46} levels={1} feature/>}
      <Tree x={8} y={19} size={.75}/>
      <Tree x={multi?84:52} y={19} size={.29}/>
      <Tree x={multi?95:60} y={20} size={.36}/>
      <Tree x={109} y={18} size={.42}/>
    </g>
  </svg>;
}

export function StreetIllustration({ kind, view }: { kind: "adu" | "middle"; view: TownView }) {
  const en = view.lang === "en";
  const parts = view.illustration.parts;
  const forms: Form[] = kind === "adu" ? ["cottage","garage","addition"] : ["house","duplex","fourplex"];
  const notes = en ? {
    house: "One home on the lot.", cottage: "A separate home behind the house.", garage: "A new home inside the existing garage.", addition: "A new wing with its own entrance.", duplex: "Two homes side by side.", fourplex: "Two homes on each floor."
  } : {
    house:"Una vivienda en el terreno.", cottage:"Una vivienda aparte detrás de la casa.", garage:"Una vivienda dentro del garaje actual.", addition:"Un ala nueva con entrada propia.", duplex:"Dos viviendas contiguas.", fourplex:"Dos viviendas por piso."
  };
  return <figure className="street" data-illustration="true">
    <div className="street-legend">
      <span>{en ? "Illustration" : "Ilustración"}</span>
      <span className="street-existing">{parts.house}</span>
      <span className="street-proposed">{en ? "Proposed housing" : "Vivienda propuesta"}</span>
    </div>
    <ul className="street-key">{forms.map(form => <li key={form}>
      <Lot form={form}/>
      <strong>{parts[form]}</strong>
      <span>{notes[form]}</span>
    </li>)}</ul>
    <figcaption className="street-caption">{view.illustration.caption}</figcaption>
  </figure>;
}
