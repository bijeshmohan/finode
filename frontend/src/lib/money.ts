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
  const [, sign = "", whole = "", fraction = ""] = /^(-?)(\d*)\.?(\d*)$/.exec(plain) ?? [];
  const digits = whole.replace(/^0+(?=\d)/, "") || "0";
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

/** The currency beside an amount: its sign in front where it has one (₹1,200.00, ₹−5.00), else its code after. */
export function withCurrency(text: string, code: string | null): string {
  if (!code) return text;
  const symbol = SYMBOLS[code];
  return symbol === undefined ? `${text} ${code}` : `${symbol}${text}`;
}

/** Which way an amount goes: "+" in, "−" out, none for a move that is neither (or a zero). */
export type Sign = "+" | "−" | "";

/** The sign a balance shows by its own value: "+" above zero, "−" below, none at zero. */
export function signOf(value: string): Sign {
  const text = formatMoney(value, "western");
  if (!/[1-9]/.test(text)) return "";
  return text.startsWith(MINUS) ? MINUS : "+";
}

/** An amount with its sign in front of the currency (+₹1,200.00, −₹500.00, ₹0.00; +5.00 USD): the digits are the
 * amount's size, the sign says which way it went (the owner's choice, 2026-12-07). */
export function signedMoney(value: string, grouping: Grouping, code: string | null, sign: Sign): string {
  const text = formatMoney(value, grouping);
  return sign + withCurrency(text.startsWith(MINUS) ? text.slice(MINUS.length) : text, code);
}
