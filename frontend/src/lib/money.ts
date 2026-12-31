// Amounts in the app's words, worked on the string so no digit is lost to floating point. shared/examples/format_cases.json holds
// the cases, and the server's own sentences (backend/finode/formatting.py) to the same `money` answers.
import { type Grouping, groupDigits } from "./amount";

const MINUS = "−"; // a true minus sign lines up with "+" and reads better than a hyphen
const SYMBOLS: Readonly<Record<string, string>> = { INR: "₹" };

/** Grouped digits, and decimals only when the amount has a fraction, then at least two: 100.00000000 is 100, 1870.5 is
 * 1,870.50, 0.01250000 is 0.0125 (the owner's choice, 2026-12-12: no .00 on whole amounts). A value that is not a decimal
 * number comes back as it is. */
export function formatMoney(value: string, grouping: Grouping): string {
  const plain = plainDecimal(value.trim());
  if (plain === null) return value;
  const sign = plain.startsWith("-");
  const [whole = "", fraction = ""] = plain.replace("-", "").split(".");
  const digits = whole.replace(/^0+(?=\d)/, "");
  const trimmed = fraction.replace(/0+$/, "");
  const decimals = trimmed ? "." + trimmed.padEnd(2, "0") : "";
  return (sign ? MINUS : "") + groupDigits(digits, grouping) + decimals;
}

/** A decimal as plain digits: "1E-7" is "0.0000001", "+5" is "5" (the API writes Decimals the way Python's str() does).
 * Null for anything that is not a decimal number. */
function plainDecimal(text: string): string | null {
  const match = /^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(text);
  if (!match || (match[2] === "" && (match[3] ?? "") === "")) return null;
  const [, sign = "", whole = "", fraction = "", exponent = "0"] = match;
  const digits = whole + fraction;
  const point = whole.length + Number(exponent);
  const padded = point < 0 ? "0".repeat(-point) + digits : digits.padEnd(point, "0");
  const at = Math.max(point, 0);
  return `${sign === "-" ? "-" : ""}${padded.slice(0, at) || "0"}.${padded.slice(at)}`;
}

/** The currency's own sign, where it has one. */
export function symbolOf(code: string | null): string | undefined {
  return code ? SYMBOLS[code] : undefined;
}

/** The currency beside an amount: its symbol in front where it has one (₹1,200, − ₹5), else its code after (−5 USD). */
export function withCurrency(text: string, code: string | null): string {
  if (!code) return text;
  const symbol = SYMBOLS[code];
  if (symbol === undefined) return `${text} ${code}`;
  return text.startsWith("−") ? `−${SIGN_GAP}${symbol}${text.slice(1)}` : `${symbol}${text}`;
}

/** What stands between a sign and the ₹: a narrow space that never breaks a line. The ₹ has two bars of its own, and a sign
 * against them reads as a third (the owner's choice, 2026-12-29). */
export const SIGN_GAP = "\u202f";

/** The sign an amount shows: "+" for money that came in, "−" below zero, none for the rest. */
export type Sign = "+" | "−" | "";

/** The sign a balance shows: none, held or owed, since its page or heading says which; "−" once an account is below zero,
 * "+" once more was paid on a card or a loan than was `owed` (the owner's choice, 2026-12-29). */
export function balanceSign(value: string, owed = false): Sign {
  const text = formatMoney(value, "western");
  if (!text.startsWith(MINUS) || !/[1-9]/.test(text)) return "";
  return owed ? "+" : MINUS;
}

/** An amount with its sign, if any, in front of the currency (+ ₹1,200, − ₹500, ₹0; +5 USD): the digits are the amount's
 * size. */
export function signedMoney(value: string, grouping: Grouping, code: string | null, sign: Sign): string {
  const text = formatMoney(value, grouping);
  const size = withCurrency(text.startsWith(MINUS) ? text.slice(MINUS.length) : text, code);
  if (sign === "") return size;
  return sign + (symbolOf(code) === undefined ? "" : SIGN_GAP) + size;
}
