// A page of finode stopped working: what a crash report says of it, and whether this browser may send one (off until the
// person says so; docs/developer/reference/observability.md, "Crash reports"). An error's message can repeat what a
// person typed, so only its type and the places in finode's own files are ever taken from it.
import { ApiError } from "../api/client";
import type { components } from "../api/schema";

export type CrashReport = components["schemas"]["CrashReport"];

/** null: never asked. */
export type CrashChoice = "on" | "off" | null;

const KEY = "finode_crash_reports";
const PLACES = 60;

export function readCrashChoice(): CrashChoice {
  try {
    const kept = localStorage.getItem(KEY);
    return kept === "on" || kept === "off" ? kept : null;
  } catch {
    return "off"; // Nowhere to keep an answer: it would be asked for every time.
  }
}

export function chooseCrashReports(on: boolean): void {
  try {
    localStorage.setItem(KEY, on ? "on" : "off");
  } catch {
    // Storage refused (a private window): nothing is sent later.
  }
}

/** A name as code has it; anything else becomes "_". */
function plain(name: string): string {
  return name.replace(/[^\w$.<>-]/g, "_").slice(0, 80);
}

/** Chrome writes "at name (address:1:2)" or "at address:1:2", Safari and Firefox "name@address:1:2". Every other line
 * (the message, which can be several) is left out, and so is a file that is not finode's own (a browser extension's). */
function place(line: string, origin: string): string | null {
  const found =
    /^\s*at (?:(?:async |new )?(.*?) \()?(\S+?):(\d+):(\d+)\)?$/.exec(line) ?? /^(.*?)@(\S+?):(\d+):(\d+)$/.exec(line);
  const [, name, address, row, column] = found ?? [];
  if (address === undefined || row === undefined || column === undefined) return null;
  const file = address.startsWith(`${origin}/`) ? address.slice(origin.length).replace(/[?#].*$/, "") : "";
  if (!/^\/[\w./@-]+\.(js|mjs|ts|tsx)$/.test(file)) return null;
  return `${name ? plain(name) : "-"}@${file}:${row}:${column}`.slice(-200);
}

/** The browser and its version, "Chrome 143": nothing that would tell one person's from another's. */
function browser(agent: string): string {
  const known: [RegExp, string][] = [
    [/Edg\w*\/(\d+)/, "Edge"],
    [/(?:Firefox|FxiOS)\/(\d+)/, "Firefox"],
    [/(?:Chrome|CriOS)\/(\d+)/, "Chrome"],
    [/Version\/(\d+)\S* .*Safari/, "Safari"],
  ];
  for (const [pattern, name] of known) {
    const version = pattern.exec(agent)?.[1];
    if (version !== undefined) return `${name} ${version}`;
  }
  return "another browser";
}

/** finode's version on the web is the name of its built file, which changes with every build ("index-B1x2y3"). */
function version(): string {
  const entry = document
    .querySelector<HTMLScriptElement>('script[type="module"][src^="/assets/"]')
    ?.getAttribute("src");
  return plain(entry?.replace(/^\/assets\/|\.js$/g, "") ?? "development").slice(0, 60);
}

/** What is told of an error; null when it is not finode's code that failed (an answer of the server, a lost connection,
 * something the browser or an extension threw). */
export function describeCrash(error: unknown): CrashReport | null {
  if (!(error instanceof Error) || error instanceof ApiError) return null;
  const places = (error.stack ?? "")
    .split("\n")
    .map((line) => place(line, window.location.origin))
    .filter((found) => found !== null)
    .slice(0, PLACES);
  if (places.length === 0) return null;
  return {
    app: "web",
    version: version(),
    system: browser(navigator.userAgent),
    error: plain(error.name) || "Error",
    places,
  };
}

/** A request that never reached the server: the browsers' own words for it. */
export function isLostConnection(error: unknown): boolean {
  return error instanceof TypeError && /fetch|load failed|networkerror/i.test(error.message);
}
