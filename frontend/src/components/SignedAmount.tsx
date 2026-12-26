// An amount in a list with its sign before the currency (+₹1,200, −₹40.50, ₹500). The sign and the ₹ are drawn
// in the text face, close together, so they do not each take a figure's full width; the digits stay in the figure face
// and line up (option A of the owner's spacing choice, 2026-12-07).
import { useCurrency, useGrouping } from "../hooks/currency";
import { formatMoney, type Sign, withCurrency } from "../lib/money";
import styles from "./SignedAmount.module.css";

export function SignedAmount({ value, sign }: { value: string; sign: Sign }) {
  const code = useCurrency();
  const formatted = formatMoney(value, useGrouping());
  const digits = formatted.startsWith("−") ? formatted.slice(1) : formatted;
  if (code !== "INR") return <>{sign + withCurrency(digits, code)}</>;
  return (
    <>
      <span className={styles.prefix}>{sign}₹</span>
      {digits}
    </>
  );
}
