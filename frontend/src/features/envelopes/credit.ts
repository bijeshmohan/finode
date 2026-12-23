/** What Credit Dues (finode's own envelope) says under its name: the money in it is what is owed on credit. */
export function creditLine(balance: string): string {
  if (balance.startsWith("-")) return "You have paid more than you owe";
  return /[1-9]/.test(balance) ? "Kept for what you owe on credit" : "Nothing owed on credit";
}
