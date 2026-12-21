/** Keep the reviewed words, without the page and line tags on the archived transcript. */
export function billExample(printing: string) {
  const text = "HB 2186, Printer's No. 3373\n\n" + printing.replace(/\r\n?/g, "\n").replace(/^p\d+ l\d+: ?/gm, "");
  const revised = text.replace("(13) Additional off-street parking shall not be required",
    "(13) One additional off-street parking space shall be required");
  return { text, revised };
}

/** Name only the two built-in texts. Do not expose pasted words or file names in the toolbar. */
export function billReaderLabel(text: string | undefined, sample: ReturnType<typeof billExample>): string {
  if (!text) return "Test bill text";
  if (text === sample.text) return "HB 2186 example";
  if (text === sample.revised) return "HB 2186 (edited)";
  return "Your draft";
}
