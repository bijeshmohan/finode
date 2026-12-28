// The line under the name of an account, a category or an envelope (the owner's choice, 2026-12-25: as a tag's list has
// it): the month (or a card's billing cycle) and how much the page lists, "December · 14 transactions", as the phones say it
// under their titles. With nothing in it only the month: the page itself says so. The bars choose it (PeriodBars).
import styles from "./PeriodLine.module.css";

export function PeriodLine({
  period,
  count,
  noun,
  plural = `${noun}s`,
  more,
}: {
  /** "December", or a cycle's days. */
  period: string;
  count: number;
  /** What is counted: "transaction". */
  noun: string;
  plural?: string;
  /** What the period comes to, said after the count: "7,250 spent". */
  more?: string | undefined;
}) {
  return (
    <p className={styles.line} data-testid="summary">
      <b>{period}</b>
      {count > 0 && ` · ${String(count)} ${count === 1 ? noun : plural}${more ? ` · ${more}` : ""}`}
    </p>
  );
}
