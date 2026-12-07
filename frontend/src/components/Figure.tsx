// A large amount with its currency: the rupee sign in front for INR, set apart (smaller,
// lighter, raised; a negative has its minus after the sign: ₹−5.00), the code after it, small, for anything else.
// Given a `sign`, the figure is signed as lists are: the sign before the currency (+₹1,200.00, −₹500.00).
import { useCurrency, useGrouping } from "../app/currency";
import { formatMoney, type Sign } from "../lib/money";
import styles from "./Figure.module.css";

export function Figure({ value, sign }: { value: string; sign?: Sign }) {
  const code = useCurrency();
  const formatted = formatMoney(value, useGrouping());
  const text = sign !== undefined && formatted.startsWith("−") ? formatted.slice(1) : formatted;
  if (code === "INR")
    return (
      <>
        {sign}
        <span className={styles.cur}>₹</span>
        {text}
      </>
    );
  return (
    <>
      {sign}
      {text}
      {code && <small> {code}</small>}
    </>
  );
}
