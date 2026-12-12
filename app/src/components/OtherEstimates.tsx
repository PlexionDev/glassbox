/**
 * The "Other ways to estimate this" block (lib/otherEstimates.ts): a titled, closed-by-default details element holding
 * the missing-middle alternatives, each named, below the one figure and its upper-end label. Children (the Census-basis
 * drawing on the guided answer) render inside the block, so every other figure sits in one place.
 */
import type { ReactNode } from "react";
import type { OtherEstimates as Block } from "../../lib/otherEstimates.ts";

export function OtherEstimates({ block, className, children }: { block: Block | null; className?: string; children?: ReactNode }) {
  if (!block) return null;
  return (
    <details className={`other-estimates${className ? ` ${className}` : ""}`} data-other-estimates="true">
      <summary>{block.title}</summary>
      <p className="other-estimates-intro">{block.intro}</p>
      <ul>
        {block.items.map((x) => <li key={x.what}><strong>{x.what}.</strong> {x.text}</li>)}
      </ul>
      {children}
    </details>
  );
}
