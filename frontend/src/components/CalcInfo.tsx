// The small caret beside a hero's label (the "i" until 2026-12-12) and the panel it opens: the sum behind the figure, with the person's own numbers.
// A negative line flips its sign, so every line is a positive number and the column adds up.
import { type ReactNode, useId } from "react";

import { useCurrency, useGrouping } from "../hooks/currency";
import { Icon } from "./Icon";
import { formatMoney, withCurrency } from "../lib/money";
import styles from "./CalcInfo.module.css";

export interface CalcLine {
  label: string;
  amount: string;
  sign: "" | "+" | "−";
}

export function CalcButton({ what, open, onToggle }: { what: string; open: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      className={`${styles.infoButton} ${open ? styles.infoOpen : ""}`.trim()}
      aria-label={`How ${what} is worked out`}
      aria-expanded={open}
      title="How this is worked out"
      onClick={onToggle}
    >
      <Icon name="caret" />
    </button>
  );
}

export function CalcPanel({
  lines,
  totalLabel,
  total,
  note,
  children,
}: {
  lines: CalcLine[];
  totalLabel: string;
  total: string;
  note: string;
  /** What follows the note (the Budgets sum: what is coming up this month). */
  children?: ReactNode;
}) {
  const code = useCurrency();
  const grouping = useGrouping();
  const headingId = useId();
  const money = (value: string) => withCurrency(formatMoney(value, grouping), code);
  return (
    <section className={styles.calcPanel} aria-labelledby={headingId}>
      <h3 id={headingId}>How this is worked out</h3>
      {lines.map(({ label, amount, sign }) => {
        const flipped = amount.startsWith("-");
        const shown = flipped ? amount.slice(1) : amount;
        const plus = (sign === "+" && !flipped) || (sign === "−" && flipped);
        const lineClass = sign ? (plus ? styles.plus : styles.minus) : "";
        return (
          <p key={label} className={`${styles.calcLine} ${lineClass}`.trim()}>
            <span>{label}</span>
            <b>{money(shown)}</b>
          </p>
        );
      })}
      <p className={`${styles.calcLine} ${styles.calcTotal}`}>
        <span>{totalLabel}</span>
        <b>{money(total)}</b>
      </p>
      <p className={styles.calcNote}>{note}</p>
      {children}
    </section>
  );
}
