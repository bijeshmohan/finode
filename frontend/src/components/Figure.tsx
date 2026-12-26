// A large amount with its currency: the rupee sign in front for INR, set apart (smaller,
// lighter, raised; a negative has its minus after the sign: ₹−5.00), the code after it, small, for anything else.
// Its digits roll to a new value (Digits). Given a `sign`, the figure is signed as lists are, the sign small with the ₹ so the digits lead (+₹1,200).
import { useCurrency, useGrouping } from "../hooks/currency";
import { formatMoney, type Sign } from "../lib/money";
import { Digits } from "./Digits";
import styles from "./Figure.module.css";

export function Figure({ value, sign }: { value: string; sign?: Sign }) {
  const code = useCurrency();
  const formatted = formatMoney(value, useGrouping());
  const text = sign !== undefined && formatted.startsWith("−") ? formatted.slice(1) : formatted;
  if (code === "INR")
    return (
      <>
        <span className={styles.cur}>{sign}₹</span>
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
