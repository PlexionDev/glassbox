// The live check lane (tools/f5_live_check.ts findings of 2026-12-16): the guided steps keep to a 375 px window, and the
// 3D map never starts a camera move inside MapLibre's own moveend (which MapLibre also fires from inside stop(), so an
// ease begun there leaves a frame callback queued after its frame function is cleared: "this._onEaseFrame is not a
// function"). The page checks themselves run in the live check; these keep the causes from coming back.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const APP = join(import.meta.dirname, "..", "..", "app");
const read = (p: string) => readFileSync(join(APP, p), "utf8");

test("a guided step may shrink below its widest menu, and the menu keeps to the step (no sideways scroll at 375 px)", () => {
  const css = read("src/theme/theme.css");
  assert.match(css, /\.step \{ min-width: 0; \}/, "a fieldset defaults to min-width: min-content");
  assert.match(css, /\.step \.field \{[^}]*max-width: 100%/);
  assert.match(css, /\.step \.field select \{[^}]*max-width: 100%/);
  for (const e of ["home.tsx", "guided.tsx"]) assert.match(read(`src/entries/${e}`), /theme\/theme\.css/, `${e} loads theme.css`);
});

test("the 3D map's moveend handler moves the camera only on a later frame, and not while the map is moving or gone", () => {
  const src = read("src/components/hero/FrontDoor.tsx");
  const at = src.indexOf('m.on("moveend", () => {');
  assert.ok(at > 0, "the moveend handler is found");
  const body = src.slice(at, src.indexOf("\n        });", at));
  const deferred = body.indexOf("requestAnimationFrame(");
  assert.ok(deferred > 0, "the handler defers its work to the next frame");
  for (const call of ["easeTo(", "flyTo(", "jumpTo(", "fitBounds("]) {
    const i = body.indexOf(call);
    assert.ok(i < 0 || i > deferred, `${call} is not called synchronously inside moveend`);
  }
  assert.match(body.slice(deferred), /if \(dead \|\| map\.current !== m \|\| m\.isMoving\(\)\) return;/);
});
