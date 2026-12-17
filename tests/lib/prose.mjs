// Shared by the README and write-up tests: the measured numbers in a Markdown text's prose.

/** Prose only: no code blocks, inline code, link targets, HTML attributes, or version-like names (Llama 3.3 70B, @1.0.0). */
export function proseNumbers(text) {
  const prose = text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`[^`]*`/g, " ")
    .replace(/\]\([^)]*\)/g, "]")
    .replace(/<[^>]*>/g, " ")
    .replace(/^\s*\d+\.\s/gm, " ")
    .replace(/\b(?:Llama|Small|GLM|OFL|Python|Node|version)\s+\d+(?:\.\d+)*/g, " ");
  const found = [];
  for (const m of prose.matchAll(/(?<![\w.@])\d[\d,]*(?:\.\d+)?(?![\w.]*\d)(?![A-Za-z])/g)) found.push(m[0].replace(/,$/, ""));
  return found;
}

/** The numbers that do not appear in `measurements` as a whole number. */
export function notIn(numbers, measurements) {
  return numbers.filter((n) => !new RegExp(`(?<![\\d.])${n.replace(/\./g, "\\.")}(?![\\d])`).test(measurements));
}
