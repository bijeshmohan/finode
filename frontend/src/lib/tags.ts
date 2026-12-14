// A tag's name as the server keeps it (backend/finode/tags.py, the owner's rules of 2026-12-14): 1 to 30 lower-case
// letters, digits and hyphens, starting with a letter, never ending with a hyphen or holding two together. A space
// typed in one becomes a hyphen. The server checks every tag again.
export const MAX_TAG = 30;
export const MAX_TAGS = 10;
const NAME = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;

/** What was typed, in a tag's one form: no #, lower case, spaces made hyphens. */
export function cleanTag(text: string): string {
  return text.trim().replace(/^#+/, "").trim().toLowerCase().replace(/\s+/g, "-");
}

/** Why the typed text cannot be a tag yet, in one line, or null when it can. Empty text has no problem to show. */
export function tagProblem(text: string): string | null {
  const name = cleanTag(text);
  if (name === "" || (NAME.test(name) && name.length <= MAX_TAG)) return null;
  if (!/^[a-z]/.test(name)) return "A tag starts with a letter";
  if (/[^a-z0-9-]/.test(name)) return "Only letters, digits and hyphens";
  if (name.includes("--")) return "No two hyphens together";
  if (name.endsWith("-")) return "A tag can't end with a hyphen";
  return `Up to ${String(MAX_TAG)} letters`;
}

export function isTag(text: string): boolean {
  const name = cleanTag(text);
  return name !== "" && tagProblem(name) === null;
}
