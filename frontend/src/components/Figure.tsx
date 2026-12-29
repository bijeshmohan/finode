// A large amount with its currency: the rupee sign in front for INR, set apart (smaller,
// lighter, raised), the code after it, small, for anything else. Its digits roll to a new value (Digits).
// A `sign` stands small with the ₹, a narrow space between them, so the digits lead; none given, a value below zero has its
// minus. A minus is rare and matters, so it keeps the figure's colour.
import { useCurrency, useGrouping } from "../hooks/currency";
import { balanceSign, formatMoney, type Sign, SIGN_GAP } from "../lib/money";
import { Digits } from "./Digits";
import styles from "./Figure.module.css";

export function Figure({ value, sign = balanceSign(value) }: { value: string; sign?: Sign }) {
  const code = useCurrency();
  const formatted = formatMoney(value, useGrouping());
  const text = formatted.startsWith("−") ? formatted.slice(1) : formatted;
  if (code === "INR")
    return (
      <>
        <span className={sign === "−" ? `${styles.cur} ${styles.below}` : styles.cur}>{sign && sign + SIGN_GAP}₹</span>
        <Digits text={text} />
      </>
    );
  return (
    <>
      {sign}
      <Digits text={text} />
      {code && <small> {code}</small>}
    </>
  );
}
