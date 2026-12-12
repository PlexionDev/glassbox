# Accessibility check (D-456, a11y lane)

A keyboard and screen-reader check of every page of the built app, run on 2026-12-10 against `npm run build` in `app/`, served locally, in the system Chrome driven by Playwright (playwright-core 1.48.2). Every request outside the local server was blocked, so the check made no network calls.

Automated rules came from axe-core 4.11.4 (WCAG 2.0 and 2.1 A and AA, plus best practice), read from an offline copy already on this machine and injected into each page. It is a checking tool only: it is not a dependency of the app or the tests (its MPL licence is on the banned list for dependencies). The parts that can regress are locked in by `tests/app/a11y.test.ts`, which needs no browser.

## What was checked

Pages (2026-12-10, before the front lane moved the map to `/`): `/` (guided answer), `/3d-map/` (United States and Pennsylvania with HB 2186, House and Senate), `/workspace/` (state and a House district), `/map/`, `/national/`, `/compare/` (with two picks), `/chamber/`, `/states/`, `/scorecard/`, `/outputs/`.

For each page and each state reached by keyboard:

- every control reached with Tab and operated with Enter, Space or the arrow keys, with a visible focus ring;
- names and roles of controls, dialogs, maps, charts and tables (axe rules plus a read of the source);
- the map regions, columns and pickers: each map has a text equivalent on its page (the district table on `/map/` and `/states/`, Find a district on `/3d-map/`, the place list on `/workspace/`, the state list and table on `/national/`);
- status changes: the answer, the scope, the comparison and the Find results;
- text alternatives for charts and pictures;
- colour contrast of the light site to WCAG AA (4.5:1 for text, 3:1 for focus rings).

Flows run by keyboard: a state picked on the guided answer with the arrow keys; Show the math opened and closed with Escape (focus returns to the figure); Find a district opened, a name typed and a district chosen on the 3D map; How was this made? opened; a district chosen from the district map's table; a state chosen on the national map with the arrow keys.

## Found and fixed

1. **Find a district closed itself while typing.** The dialog opened on its Close button, so the space in "District 12" pressed Close. It now opens in the search box, and the number of matches is announced.
2. **Middle estimate chip under AA.** Cobalt text on the soft cobalt chip was 4.2:1. A new token, `--hero-cobalt-text`, gives 5.5:1 (the 3D map's dark values are unchanged).
3. **Workspace notes under AA on grey panels.** `--hero-muted` was 4.45:1 on the workspace's grey panels; it is now `#536377` (5.2:1 there, 6.1:1 on white).
4. **Focusable map canvas inside an image.** On the 3D map, the district map and the workspace, the map box had `role="img"`, which hides the focusable map canvas (arrow keys pan, plus and minus zoom) from screen readers. The box is now a labelled group that names the text equivalent, and the canvas has its own name with the keys. The canvas also draws its focus ring inside its edge, where the map box does not clip it.
5. **3D map toggles.** View and Areas used radio roles without arrow-key handling; they are now buttons with a pressed state.
6. **Hover readings on the 3D map** were a live region, so every pointer move was read out. They are now for the mouse only; the same figures are in Find a district and in the district reading.
7. **District panel outside a landmark.** The district map's panel was an `aside` inside another landmark (flagged on `/states/`); it is now a named section.
8. **Workspace lines outside a landmark.** The bill status, members and scope lines above the answer are now in a named region.
9. **Status not announced.** The workspace's answer line and the comparison's picks ("Comparing HB 2186, SB 1346") are now announced.
10. **Names ignored.** Two `div` elements had an `aria-label` but no role (the workspace map legend and the outputs page's save and print buttons); they are now labelled groups.
11. **Hidden text visible in the workspace.** The workspace does not load the main stylesheet, so text meant for screen readers only was shown there; it now defines that class itself.
12. **Timeline zoom.** The chart's name told screen-reader users to drag; it now names the range buttons too.

## District members

Picking a House or Senate district now shows its member next to the median, the range and How was this made? on the 3D map, in the district map's panel (`/map/` and `/states/`) and, as before, in the workspace. Names come from the committed Open States record (`app/public/bundles/members/`, CC0), with an initials avatar, a link to the official page and the record's date; no party, votes or contact details. The panel is never blank: while the record loads, if it cannot be read, if the seat has no member in the record, or if a name is withheld, it says so plainly. Every Pennsylvania House and Senate district has a named member in the record dated November 26, 2026; four New Hampshire and three Oklahoma districts have none there and show the plain vacant line.

## Reachability

The home page and the 3D map carry the site header, and the workspace carries the same links above its question bar: Guided answer, Compare reforms, Chamber view, District map, National map, State data, Test record, Workspace and 3D map. No link was missing; the test now fails if one goes.

## Left as is

- The national map's states show focus with a drawn outline rather than a CSS outline; it was checked by eye and is clear (heavy dark outline on the focused state).
- The 3D map in the system's dark setting was not part of this check: the light site is the subject, and the 3D map page is the only page with a dark version (D-454).
- MapLibre's own keyboard panning is kept as it ships; every figure on a map is also in text on the same page, so nothing depends on panning.

## Front lane recheck (D-4xx (front lane), 2026-12-10)

The 3D map became the home page (`/`; `/3d-map/` now sends its address there), lost the site header and its dark version, and gained a heat-topo surface, hover names and a More menu with every page. Rechecked the same way (built app, system Chrome via Playwright, network blocked, offline axe-core 4.11.4) on `/` (the United States and Pennsylvania after the flight), `/?state=PA&bill=hb2186`, `/?state=PA&bill=hb2186&level=senate&area=001`, `/?state=PA&level=counties`, `/guided/`, and the other pages: no violations on any of them, and every focusable control shows a focus ring (the national map's drawn state outline is as noted above).

- **Reachability:** the map page has no site header; its control card has a More disclosure (a `details` with its `summary`, so Enter and Space open it; Escape closes it and returns focus) listing every page: 3D map (home), Guided answer, Compare reforms, Chamber view, District map, National map, State data, Test record and Workspace. Every other page keeps the light header with the same links.
- **Hover names** (state, county, House or Senate district with its member) are for the mouse only and are not a live region; keyboard and screen-reader users get the same names through Find a district and the area reading, and the map container's label names the surface and that list.
- **The surface** has no figure of its own; its legend line says what height and color mean, and every figure stays in text in the reading card and the area reading.
- **Contrast:** the map page is white; the legend, tagline and hover label use the existing ink and muted tokens on white (`--hero-muted` 6.1:1, `--hero-ink-soft` above 9:1).
