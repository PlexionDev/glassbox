/**
 * Read aloud with the browser's own speech (D-540). Only voices on this device are used (SpeechSynthesisVoice
 * localService), so no text goes to an online voice service; with none for the language the button is off and says why.
 */
import { useEffect, useState } from "react";
import { UI } from "../../../lib/town/ui.ts";
import type { Lang } from "../../../lib/town/text.ts";

/** The first on-device voice for the language, if any. */
export function localVoice(voices: SpeechSynthesisVoice[], lang: Lang): SpeechSynthesisVoice | null {
  const mine = voices.filter((v) => v.localService && v.lang.toLowerCase().replace("_", "-").startsWith(lang));
  const tag = (v: SpeechSynthesisVoice) => v.lang.replace("_", "-");
  return mine.find((v) => /-us$/i.test(tag(v))) ?? mine.find((v) => /-mx$/i.test(tag(v))) ?? mine[0] ?? null;
}

export function ReadAloud({ lines, lang }: { lines: string[]; lang: Lang }) {
  const synth = typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() => synth?.getVoices() ?? []);
  const [speaking, setSpeaking] = useState(false);
  useEffect(() => {
    if (!synth) return;
    const load = () => setVoices(synth.getVoices());
    synth.addEventListener("voiceschanged", load);
    load();
    // some browsers fill the list a moment later without an event: look again a few times
    const timers = [200, 600, 1500, 3000].map((ms) => window.setTimeout(load, ms));
    return () => { synth.removeEventListener("voiceschanged", load); timers.forEach((x) => window.clearTimeout(x)); synth.cancel(); };
  }, [synth]);
  // stop when the words change (another town, bill or language)
  useEffect(() => { synth?.cancel(); setSpeaking(false); }, [synth, lines.join("\n"), lang]);
  const t = UI[lang];
  const voice = localVoice(voices, lang);
  if (!synth || !voice) return <p className="text-note town-novoice" data-read-aloud="off">{t.noVoice}</p>;
  const start = () => {
    synth.cancel();
    lines.forEach((text, i) => {
      const u = new SpeechSynthesisUtterance(text);
      u.voice = voice;
      u.lang = voice.lang;
      u.rate = 0.95;
      if (i === lines.length - 1) u.onend = () => setSpeaking(false);
      synth.speak(u);
    });
    setSpeaking(true);
  };
  const stop = () => { synth.cancel(); setSpeaking(false); };
  return speaking
    ? <button type="button" className="button" onClick={stop} data-read-aloud="stop">{t.stop}</button>
    : <button type="button" className="button" onClick={start} data-read-aloud="start">{t.readAloud}</button>;
}
