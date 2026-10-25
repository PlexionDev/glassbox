# HERO-PROTOTYPE.md: animated home page hero
Build a working, animated prototype of the Glassbox home page hero so Paul can react to the real motion, not pictures. Visual target: the attached static frame (`glassbox_static_hero.png`), with the corrections below.

## Ground rules
1. **Private and local only (D-258).** Runs on Paul's Mac in local dev. Do not publish, deploy, share or push to any public remote.
2. **Feature branch,** for example `ui/hero-prototype`. Production model code, freeze-3 outputs and every registered score stay untouched.
3. **No invented numbers.** Every figure comes from the committed freeze-3 outputs, read through the same code path the app uses, so the Rules Gate number check covers it. If a value doesn't exist in the outputs, show nothing rather than a placeholder that looks real.
4. **Counties and districts only.** Glassbox forecasts how many homes by area. Never draw results on individual parcels or buildings, and do not include a "Parcels" layer.
5. **Data sources through the source guard.** Boundaries from Census TIGER/Line (already used in the repo). Terrain and land-cover styling only from openly licensed sources with recorded terms (for example USGS/NASA elevation, NLCD land cover); no Google or other restricted map or satellite tiles. Record each source and its licence.
6. **Visual design stays in a theme layer** (colors, type, spacing as tokens) so the look can be swapped. No em dashes or en dashes in any on-screen text.
7. **Report format:** Bottom line / Decisions for Paul / Decided for you.

## What to build
A full-width home page hero, one view that changes in place (no side-by-side panels), with:
- **Top bar:** Paul's Glassbox logo (ask for the file; until then, the wordmark in text), and three controls: **State, Bill, Economy** (typical, expansion, downturn), plus one primary button: **Full result**.
- **The map:** a 3D, bird's-eye map with natural colors (terrain greens, water blues, soft neutrals), real state, county and House/Senate district boundaries, and extruded columns.
- **The answer panel** (right side on desktop, below the map on phone):
  - context line: state, bill, and confidence label in plain words
  - the answer sentence built from real outputs: "[Bill] would likely add about [median] homes over five years, between [P10] and [P90]."
  - the range drawn as the hero visual of the panel (80% range, most likely marker), with "Compared with current law" and the forecast years
  - any required caveat for that result, beside the number (for missing-middle results, the D-287 sensitivity wording, exactly as committed)
  - the biggest driver of the result, in one line
  - the line "Every number opens to its calculation, assumptions and sources."
  - buttons: **How was this made?** and **Find a district**
- **Legend** for column colors, and a small toggle: **Counties / House districts / Senate districts**.

## The animation (the point of the prototype)
1. **At rest (national view):** the contiguous United States from above (with Alaska and Hawaii insets), each state showing a subtle column for its real current-law five-year baseline (labelled as such). Gentle idle motion is allowed (a very slow camera drift), nothing flashy.
2. **State selected (Pennsylvania):** the camera flies smoothly into Pennsylvania (about 1 to 1.5 seconds, eased), national columns fade out, and county boundaries draw in.
3. **Bill selected (HB 2186):** columns rise by county (or district, per the toggle) to the bill's real median added homes (about 1 second, staggered slightly by area). Colors follow housing type where the outputs provide a split; an ADU bill should read as mostly accessory units.
4. **Result settles:** the answer panel slides in with the real sentence and range; the map stays interactive.
Interaction: hovering or tapping an area shows its name, median and range; changing Bill or Economy re-runs steps 3 and 4 without reloading; choosing a district centers the map on it.

Include at least three bills to switch between: HB 2186, SB 1346, HB 2185.

## Quality bar
- Smooth on Paul's Mac in Chrome (target 60 frames per second); acceptable on a recent phone.
- Respects "reduced motion": jumps straight to the final state.
- A static fallback of the final frame for slow connections and for screenshots.
- Readable contrast and keyboard access for the controls.
- Column height scale documented on screen (for example "column height = median added homes"), linear unless that hides small areas, in which case say what scale is used.

## Technology (best in class, your choice within these)
Browser 3D mapping suited to extruded data layers and smooth camera flights (for example MapLibre GL with deck.gl layers, or three.js if that gives a better result), inside the existing web app.

## Deliverables
1. A local route (for example `/hero-prototype`) Paul can open.
2. A short screen recording of the full animation, and a PNG of the final frame.
3. A list of data sources and licences used, and any value that couldn't be shown because the outputs don't have it.

## Done when
Paul can open the local route, pick Pennsylvania and HB 2186, and watch the national view fly into the state, columns rise by county with real freeze-3 values, and the answer panel settle with the real sentence, range, confidence and any required caveat; switching bills and economies updates it smoothly; and nothing is published.
