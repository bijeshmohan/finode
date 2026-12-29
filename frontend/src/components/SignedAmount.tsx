// An amount in a list with its sign, if it has one, before the currency (+ ₹1,200, ₹40.50). The sign and the ₹ are drawn in
// the text face, a narrow space between them (the owner's choice, 2026-12-29); the digits stay in the figure face and line up.
import { useCurrency, useGrouping } from "../hooks/currency";
import { formatMoney, type Sign, SIGN_GAP, withCurrency } from "../lib/money";
import styles from "./SignedAmount.module.css";

export function SignedAmount({ value, sign }: { value: string; sign: Sign }) {
  const code = useCurrency();
  const formatted = formatMoney(value, useGrouping());
  const digits = formatted.startsWith("−") ? formatted.slice(1) : formatted;
  if (code !== "INR") return <>{sign + withCurrency(digits, code)}</>;
  return (
    <>
      <span className={styles.prefix}>{sign && sign + SIGN_GAP}₹</span>
      {digits}
    </>
  );
}
