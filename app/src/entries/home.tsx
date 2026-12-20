/**
 * The map uses the shared site header. The guided answer is at /guided/. A guided-answer link
 * shared while it was the home page (/?state=..&choice=.., D-453) is sent there with its address intact.
 */
import { startSite } from "../components/SiteFrame.tsx";
import { FrontDoor } from "../components/hero/FrontDoor.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/national.css";
import "../theme/fiscal.css";
import "../theme/hero.css";

export const page = <Shell><FrontDoor /></Shell>;

const BASE = import.meta.env.BASE_URL;
if ((location.pathname === BASE || location.pathname === BASE + "index.html") && new URLSearchParams(window.location.search).has("choice")) {
  // a page that only passes the visitor on does not offer the app for install: without this the browser starts reading
  // the manifest's icons here and the move to the next page cuts that download off (an error in the console)
  document.querySelector('link[rel="manifest"]')?.remove();
  window.location.replace(`${BASE}guided/${window.location.search}${window.location.hash}`);
} else {
  startSite(page);
}
