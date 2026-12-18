/**
 * What is known about a result, in three short lines: the range, the data it is built on and its track record
 * (D-480, Paul's ruling of 2026-12-10, replacing the single high, medium or low label). The words come from
 * lib/knownFacts.ts (knownFacts for a bill or reform, baselineFacts for current law; hero.ts puts them on HeroAnswer
 * as `known`); this component only lays them out. The specific "likely high" cautions stay where they are, beside it.
 */
import { withoutTrack, type KnownFactsView } from "../../lib/knownFacts.ts";

export function KnownFacts({ facts: all, note, className, onAbout, heldOut = false }: { facts: KnownFactsView | null; note?: string | null; className?: string; onAbout?: () => void;
  /** r7fix: the result label above carries the held-out track-record line (ResultLabel carriesHeldOut), so the track line here is left out */
  heldOut?: boolean }) {
  const facts = all && heldOut ? withoutTrack(all) : all;
  if (!facts && !note) return null;
  return (
    <div className={`known-facts${className ? ` ${className}` : ""}`} data-known-facts={facts ? "lines" : "note"}>
      {facts && (
        <dl className="known-facts-list" aria-label="What is known about this result">
          {facts.lines.map((l) => (
            <div key={l.key} className="known-fact" data-fact={l.key}>
              <dt>{l.label}:</dt> <dd>{l.text}</dd>
            </div>
          ))}
        </dl>
      )}
      {note && <p className="known-facts-note">{note}</p>}
      {onAbout && <p className="known-facts-about"><a href="#about-labels" onClick={onAbout}>How these lines are worded</a></p>}
    </div>
  );
}
