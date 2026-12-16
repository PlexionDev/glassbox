/**
 * Reading level of the town page's words (D-540): the Flesch-Kincaid grade for English, and the Fernández Huerta
 * ease score for Spanish (its usual Spanish counterpart), so the "about an eighth-grade reading level" aim is measured,
 * not claimed.
 *
 * What: Flesch-Kincaid grade = 0.39 x (words per sentence) + 11.8 x (syllables per word) - 15.59.
 *       Fernández Huerta ease = 206.84 - 0.60 x (syllables per 100 words) - 1.02 x (sentences per 100 words); 60 to 70
 *       reads as "fairly easy" (about grades 7 to 8), 70 to 80 "easy".
 *       Words are runs of letters (a number such as 1,400 counts as one word of one syllable, as it is read at a glance).
 *       Sentences end at ".", "?" or "!" followed by a space or the end (a colon does not end one), or at the end of each text given. English
 *       syllables are counted by vowel groups with the usual silent-e and -le rules; Spanish by vowel groups, with
 *       the weak vowels i and u in a diphthong counted once. Like every readability formula this is an estimate.
 * Inputs/outputs: strings in, numbers out; no I/O.
 */

export interface Reading { words: number; sentences: number; syllables: number; score: number }

const WORD = /[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’][A-Za-z]+)?|\d[\d,.]*/g;

export function syllablesEn(word: string): number {
  const w = word.toLowerCase().replace(/[^a-z]/g, "");
  if (w.length <= 3) return 1;
  const core = w.replace(/(?:[^laeiouy]es|ed|[^laeiouy]e)$/, "").replace(/^y/, "");
  return Math.max(1, core.match(/[aeiouy]{1,2}/g)?.length ?? 0);
}

export function syllablesEs(word: string): number {
  const w = word.toLowerCase().replace(/[^a-záéíóúüñ]/g, "");
  if (!w) return 1;
  // strong vowels a, e, o and accented weak vowels start a new syllable; unaccented i and u join a neighbour
  const groups = w.match(/[iuü]*[aeoáéíóú][iuü]*|[iuü]+/g)?.length ?? 0;
  return Math.max(1, groups);
}

function counts(texts: string[], syl: (w: string) => number): { words: number; sentences: number; syllables: number } {
  let words = 0, sentences = 0, syllables = 0;
  for (const t of texts) {
    const clean = t.trim();
    if (!clean) continue;
    const ws = clean.match(WORD) ?? [];
    if (!ws.length) continue;
    words += ws.length;
    syllables += ws.reduce((a, w) => a + (/^\d/.test(w) ? 1 : syl(w)), 0);
    const ends = clean.match(/[.?!](?=\s|$)/g)?.length ?? 0;
    sentences += Math.max(1, ends + (/[.?!]$/.test(clean) ? 0 : 1));
  }
  return { words, sentences, syllables };
}

/** Flesch-Kincaid grade of English texts (each text is a heading, line or paragraph). */
export function fleschKincaid(texts: string[]): Reading {
  const c = counts(texts, syllablesEn);
  const score = c.words ? 0.39 * (c.words / c.sentences) + 11.8 * (c.syllables / c.words) - 15.59 : 0;
  return { ...c, score: Math.round(score * 10) / 10 };
}

/** Fernández Huerta reading ease of Spanish texts (higher is easier). */
export function fernandezHuerta(texts: string[]): Reading {
  const c = counts(texts, syllablesEs);
  const score = c.words ? 206.84 - 0.6 * (100 * c.syllables / c.words) - 1.02 * (100 * c.sentences / c.words) : 0;
  return { ...c, score: Math.round(score * 10) / 10 };
}
