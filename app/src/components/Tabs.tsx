// Accessible tabs (WAI-ARIA tabs pattern): a tablist of buttons, arrow keys move between tabs, one visible panel.
import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";

export type TabDef = { id: string; label: string; content: ReactNode };

export function Tabs({ tabs, active, onChange, label }: { tabs: TabDef[]; active: string; onChange: (id: string) => void; label: string }) {
  const base = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const cur = tabs.find((t) => t.id === active) ?? tabs[0]!;
  const onKey = (e: KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    const to = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : step ? (i + step + tabs.length) % tabs.length : -1;
    if (to < 0) return;
    e.preventDefault();
    onChange(tabs[to]!.id);
    refs.current[to]?.focus();
  };
  return (
    <div className="tabs">
      <div role="tablist" aria-label={label} className="tab-list">
        {tabs.map((t, i) => (
          <button key={t.id} ref={(el) => { refs.current[i] = el; }} type="button" role="tab" id={`${base}-tab-${t.id}`} aria-controls={`${base}-panel-${t.id}`}
            aria-selected={t.id === cur.id} tabIndex={t.id === cur.id ? 0 : -1} className={`tab${t.id === cur.id ? " tab-active" : ""}`}
            onClick={() => onChange(t.id)} onKeyDown={(e) => onKey(e, i)}>{t.label}</button>
        ))}
      </div>
      {tabs.map((t) => (
        <div key={t.id} role="tabpanel" id={`${base}-panel-${t.id}`} aria-labelledby={`${base}-tab-${t.id}`} className="tab-panel" tabIndex={0} hidden={t.id !== cur.id}>
          {t.id === cur.id ? t.content : null}
        </div>
      ))}
    </div>
  );
}
