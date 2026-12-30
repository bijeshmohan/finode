// The Add screen's only arithmetic on money (the spec's "split preview"): what is left to allocate on a side with
// several rows, whether a row's amount is the whole total, and what a transfer with a contact does. big.js keeps every
// digit; everything else about an entry, its shares included, is worked out by the server. Also how tall the months' bars
// stand and the short amount over one (`components/PeriodBars`).
import Big from "big.js";

import { type Grouping, groupingFor } from "./amount";
import { formatMoney, SIGN_GAP, symbolOf } from "./money";

/** An amount as typed ("1,234.50", "−5") as a number, or null when it is empty or not a number. */
function read(text: string): Big | null {
  const plain = text.replace(/[,\s]/g, "").replaceAll("−", "-");
  if (!/^-?(\d+\.?\d*|\.\d+)$/.test(plain)) return null;
  return new Big(plain);
}

function sum(amounts: string[]): Big {
  return amounts.reduce((acc, text) => acc.plus(read(text) ?? 0), new Big(0));
}

export interface Allocation {
  left: string;
  over: boolean;
  balanced: boolean;
}

/** The total less the rows that have an amount, with the currency's decimal places ("400.00", "-200.00", "667"). */
export function allocation(total: string, amounts: string[], places: number): Allocation {
  const rest = (read(total) ?? new Big(0)).minus(sum(amounts));
  return { left: rest.toFixed(places), over: rest.lt(0), balanced: rest.eq(0) };
}

/** Whether a row's amount is something other than the whole total (an empty one never is). */
export function differs(amount: string, total: string): boolean {
  const own = read(amount);
  return own !== null && !own.eq(read(total) ?? 0);
}

/** Whether two typed amounts are the same number (both empty counts as the same). */
export function sameAmount(a: string, b: string): boolean {
  const one = read(a);
  const two = read(b);
  return one === null || two === null ? one === two : one.eq(two);
}

/** Whether a typed amount is more than nothing. */
export function positive(amount: string): boolean {
  return read(amount)?.gt(0) ?? false;
}

/** A typed amount that is more than nothing, or null (an empty, unreadable, zero or negative one). */
function more(text: string): Big | null {
  const value = read(text);
  return value?.gt(0) ? value : null;
}

/** What a transfer with a contact does. `owes` is what they owe you (a
 * negative one: what you owe them); `toThem` is money going to them. The amount is the row's, else the total's. Money
 * from someone who owes you pays that back first, and money to someone you owe does the same; only the rest is a new
 * loan or borrowing, which is not income or spending. */
export function contactNote(
  contact: { name: string; owes: string },
  toThem: boolean,
  amount: string,
  total: string,
  grouping: Grouping,
): string {
  const { name } = contact;
  const money = (value: Big) => formatMoney(value.toString(), grouping);
  const owes = read(contact.owes) ?? new Big(0);
  const owed = toThem ? (owes.lt(0) ? owes.neg() : new Big(0)) : owes.gt(0) ? owes : new Big(0);
  const paid = more(amount) ?? more(total) ?? new Big(0);
  if (owed.eq(0)) {
    return toThem
      ? `${name} will owe you this. It is not spending, so your budgets stay as they are.`
      : `You will owe ${name} this. It is not income, so your budgets stay as they are.`;
  }
  if (paid.eq(0)) {
    return toThem
      ? `You owe ${name} ${money(owed)}. This pays it back first.`
      : `${name} owes you ${money(owed)}. This pays it back first.`;
  }
  if (paid.lt(owed)) {
    return toThem
      ? `You pay back ${money(paid)} of the ${money(owed)} you owe ${name}.`
      : `${name} pays back ${money(paid)} of the ${money(owed)} owed to you.`;
  }
  if (paid.eq(owed)) return toThem ? `You pay back ${name} in full.` : `${name} pays back in full.`;
  const rest = money(paid.minus(owed));
  return toThem
    ? `You pay back ${money(owed)}. The other ${rest} is lent: ${name} will owe you it.`
    : `${name} pays back ${money(owed)}. The other ${rest} is borrowed: you will owe ${name} it.`;
}

/** What crossed the budget's edge: what its accounts gave less what they were given, less what others owe of it (a
 * shared bill). Above zero it left the budget, below zero it came in. */
export function crossing(gave: string[], given: string[], owed: string, places: number): string {
  return sum(gave)
    .minus(sum(given))
    .minus(read(owed) ?? 0)
    .toFixed(places);
}

/** An amount without its sign. */
export function size(amount: string): string {
  return amount.replace(/^[-−]/, "");
}

/** What an envelope holds once this entry took `amount` from it (or gave it back): how much, and whether it is short. */
export function envelopeAfter(balance: string, amount: string, back: boolean): { amount: string; short: boolean } {
  const part = read(amount) ?? new Big(0);
  const after = (read(balance) ?? new Big(0)).plus(back ? part : part.neg());
  return { amount: after.abs().toString(), short: after.lt(0) };
}

/** Amounts typed for `from`, in the same proportions for `to` (a bill's whole, then one's own share of it). Amounts that
 * were all of `from` are all of `to`: the last takes what rounding leaves. An empty one stays empty. */
export function scaled(amounts: string[], from: string, to: string, places: number): string[] {
  const [base, goal] = [read(from), read(to)];
  if (!base?.gt(0) || !goal?.gt(0) || base.eq(goal)) return amounts;
  const parts = amounts.map((text) => read(text)?.times(goal).div(base).round(places) ?? null);
  const last = parts.findLastIndex((part) => part !== null);
  if (sum(amounts).eq(base)) {
    parts[last] = goal.minus(
      parts.reduce<Big>((all, part, i) => (part && i !== last ? all.plus(part) : all), new Big(0)),
    );
  }
  return parts.map((part) => part?.toFixed(places).replace(/\.0+$/, "") ?? "");
}

/** What several amounts come to together. */
export function sumOf(amounts: string[]): string {
  return sum(amounts).toString();
}

/** How tall each month's bar is, in percent of the tallest one in view (`seen`); nothing, or less than nothing, is 0. What
 * is owed (a card, a loan) comes above zero, as on its page, and is as tall as any other balance. */
export function barShares(amounts: string[], seen: string[]): number[] {
  const height = (text: string): Big | null => {
    const value = read(text);
    return value?.gt(0) ? value : null;
  };
  const top = seen.map(height).reduce<Big>((most, value) => (value?.gt(most) ? value : most), new Big(0));
  return amounts.map((text) => {
    const value = height(text);
    if (value === null || top.eq(0)) return 0;
    return Math.min(value.div(top).times(100).round(2).toNumber(), 100);
  });
}

/** An amount in the little room over a bar: "₹186.50", "₹7,250", and from a lakh (100,000) up its first digits,
 * "₹1.92L". A currency with no sign of its own goes unsaid. */
export function shortAmount(value: string, code: string | null): string {
  const exact = read(value);
  if (exact === null) return value;
  const grouping = groupingFor(code);
  // The sign stands before the currency, as on an account's card.
  const own = symbolOf(code);
  const symbol = (exact.lt(0) ? "−" + (own === undefined ? "" : SIGN_GAP) : "") + (own ?? "");
  const size = exact.abs();
  if (size.lt(1000)) return symbol + formatMoney(size.toFixed(), grouping);
  if (size.lt(100_000)) return symbol + formatMoney(size.toFixed(0), grouping);
  const units: [number, string][] =
    grouping === "indian"
      ? [
          [7, "Cr"],
          [5, "L"],
        ]
      : [
          [9, "B"],
          [6, "M"],
          [3, "K"],
        ];
  /* v8 ignore next -- @preserve: a size this large always has a unit */
  const [zeros, letter] = units.find(([places]) => size.gte(new Big(10).pow(places))) ?? [0, ""];
  const short = formatMoney(size.div(new Big(10).pow(zeros)).toFixed(2), grouping);
  return symbol + (short.includes(".") ? short.replace(/0$/, "") : short) + letter;
}
