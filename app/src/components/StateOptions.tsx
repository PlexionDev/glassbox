import type { ReactNode } from "react";
import { stateGroups, stateOption, type MenuState } from "../../lib/stateMenu.ts";
import "../theme/state-options.css";

declare const __GLASSBOX_STATE_MENU__: Record<string, string>;

export function StateOptions({ rows, unavailable = [], national, markPending }: {
  rows: readonly MenuState[];
  unavailable?: readonly MenuState[];
  national?: boolean;
  markPending?: boolean;
}) {
  const { featured, other } = stateGroups([...rows, ...unavailable]);
  const unavailableIds = new Set(unavailable.map(s => s.abbr));
  const option = (s: MenuState) => {
    const off = unavailableIds.has(s.abbr);
    const label = s.grade || s.coverage ? stateOption(s) : __GLASSBOX_STATE_MENU__[s.abbr] ?? s.name;
    return <option key={s.abbr} value={s.abbr} disabled={off}>{off ? s.name + ": not covered"
      : label + (markPending && !s.coverage ? " (not yet)" : "")}</option>;
  };
  return <>
    {featured.length > 0 && <optgroup label="Featured examples">{featured.map(option)}</optgroup>}
    {national && <option value="US">United States</option>}
    {other.length > 0 && <optgroup label="Other states and DC · A to Z">{other.map(option)}</optgroup>}
  </>;
}

// Keep full detail in the native picker and its accessible value, even in a narrow toolbar.
export function CompactState({ name, children }: { name: string; children: ReactNode }) {
  return <span className="gb-state-picker">
    {children}
    {name && <span className="gb-state-name" aria-hidden="true">{name}</span>}
  </span>;
}
