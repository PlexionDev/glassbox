import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import "../styles.css";

const BASE = import.meta.env.BASE_URL;

createRoot(document.getElementById("root")!).render(
  <Shell>
    <h1>Glassbox Housing</h1>
    <p>Estimates of the homes a state housing bill is likely to allow, for each legislative district, as a median and an 80% range, relative to current law.</p>
    <div className="grid2">
      <a className="card tile" href={`${BASE}chamber/`}>
        <h2>Chamber view</h2>
        <p>House and Senate districts side by side, with the House and Senate ADU bills (HB 2186 and SB 1346) next to each other.</p>
      </a>
      <a className="card tile" href={`${BASE}map/`}>
        <h2>District map</h2>
        <p>Districts shaded by a measure you choose: the median, either end of the range, or how wide the range is.</p>
      </a>
    </div>
    <p className="note">Each page says which run its numbers come from; a fixture bundle of synthetic numbers is labelled as such.</p>
  </Shell>,
);
