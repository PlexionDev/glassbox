import { createRoot } from "react-dom/client";
import { NationalMap } from "../components/NationalMap.tsx";
import { Shell } from "../components/Shell.tsx";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import "../theme/theme.css";
import "../theme/national.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <h1>National map: homes likely to be permitted under current law</h1>
    <p>For 49 states and DC, each state's five-year count of new homes likely to be permitted with no reform, from its own published run, as a median with a range: the result falls inside it {RANGE_CHANCE}. Choose a state to read its figures; the table below lists each of them with the file each figure comes from.</p>
    <NationalMap />
  </Shell>,
);
