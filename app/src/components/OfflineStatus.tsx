/**
 * The offline copy on screen (app/public/sw.js, app/scripts/offline-plugin.ts): the data date of the published runs,
 * always shown; when the browser offers it, a button to install the app on this device; once the copy is saved, a
 * line saying so; and with no network, a line saying the page is the saved copy with the same figures and run IDs.
 */
import { useEffect, useState } from "react";
import { DATA_DATE, OFFLINE_LINE, dataDateLine } from "../../lib/offline.ts";

interface InstallPrompt extends Event { prompt: () => Promise<void> }

export function OfflineStatus({ compact = false }: { compact?: boolean }) {
  const [online, setOnline] = useState(() => (typeof navigator === "undefined" ? true : navigator.onLine));
  const [saved, setSaved] = useState(false);
  const [install, setInstall] = useState<InstallPrompt | null>(null);
  useEffect(() => {
    const on = () => setOnline(true), off = () => setOnline(false);
    const offer = (e: Event) => { e.preventDefault(); setInstall(e as InstallPrompt); };
    addEventListener("online", on); addEventListener("offline", off); addEventListener("beforeinstallprompt", offer);
    navigator.serviceWorker?.ready.then(() => setSaved(true), () => undefined);
    return () => { removeEventListener("online", on); removeEventListener("offline", off); removeEventListener("beforeinstallprompt", offer); };
  }, []);
  return (
    <div className={`offline-status${online ? "" : " offline-status-off"}`} data-offline={online ? "online" : "offline"} role={online ? undefined : "status"}>
      {!online && <p className="offline-line" data-offline-line="1">{OFFLINE_LINE}</p>}
      <p className="offline-date" data-data-date={DATA_DATE}>{dataDateLine(DATA_DATE)}{!compact && saved ? " Saved on this device for use with no network." : ""}</p>
      {install && online && <button type="button" className="ws-more" data-install="1" onClick={() => { void install.prompt(); setInstall(null); }}>Install the app on this device (works with no network)</button>}
    </div>
  );
}
