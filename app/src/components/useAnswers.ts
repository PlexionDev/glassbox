/** Loads the state index and a state's answer bundle from this site's own files (no other origin). */
import { useEffect, useState } from "react";
import { parseAnswers, type AnswersFile, type StateIndex } from "../../lib/answers.ts";
import { fetchReader } from "../../lib/loader.ts";

export const BUNDLES_URL = `${import.meta.env.BASE_URL}bundles`;

// The loader's same-origin reader is the app's only network call (tests/python/test_outbound_guard.py).
const reader = fetchReader(BUNDLES_URL);
const getJson = (path: string): Promise<unknown> => reader.json(path);

export function useStateIndex(): { index: StateIndex | null; error: string | null } {
  const [index, setIndex] = useState<StateIndex | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    getJson("index.json").then((x) => {
      if (!live) return;
      // Sort the visible choices only. The stored index keeps its original ordering.
      const data = x as StateIndex;
      setIndex({ ...data, states: data.states.slice().sort((a, b) => a.name.localeCompare(b.name, "en")) });
    }).catch((e: unknown) => live && setError(String(e)));
    return () => { live = false; };
  }, []);
  return { index, error };
}

export function useAnswers(folder: string | null): { answers: AnswersFile | null; error: string | null } {
  const [state, setState] = useState<{ folder: string | null; answers: AnswersFile | null; error: string | null }>({ folder: null, answers: null, error: null });
  useEffect(() => {
    if (!folder) return;
    let live = true;
    getJson(`${folder}/answers.json`)
      .then((x) => live && setState({ folder, answers: parseAnswers(x), error: null }))
      .catch((e: unknown) => live && setState({ folder, answers: null, error: e instanceof Error ? e.message : String(e) }));
    return () => { live = false; };
  }, [folder]);
  return state.folder === folder ? { answers: state.answers, error: state.error } : { answers: null, error: null };
}
