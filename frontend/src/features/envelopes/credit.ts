import type { EnvelopeRow } from "./queries";

/** What Credit Dues (finode's own envelope) says under its name. It keeps money for what is owed on credit; money
 * moved out of it (living on credit for a while) leaves it short, like any envelope, until covered. */
export function creditLine(
  row: Pick<EnvelopeRow, "balance" | "owed" | "short">,
  money: (value: string) => string,
): string {
  if (row.short) {
    const held = row.balance.startsWith("-") ? "0" : row.balance;
    return `Holds ${money(held)} of ${money(row.owed ?? "0")} owed`;
  }
  if (row.balance.startsWith("-")) return "You have paid more than you owe";
  return /[1-9]/.test(row.balance) ? "Kept for what you owe on credit" : "Nothing owed on credit";
}

/** The figure an envelope's row shows: what is in it, or for a short Credit Dues what it is short by (below zero). */
export function rowFigure(row: Pick<EnvelopeRow, "balance" | "owed" | "short" | "to_cover">): string {
  return row.owed != null && row.short ? `-${row.to_cover}` : row.balance;
}
