// The line under the name of an account, a category or an envelope (the owner's choice, 2026-12-25: as a tag's list has
// it): how much the page lists (nothing when it is empty: the page says that itself), and at the right the month (or a card's billing cycle) that chooses it.
import type { ReactNode } from "react";

import styles from "./PeriodLine.module.css";

export function PeriodLine({
  count,
  noun,
  plural = `${noun}s`,
  more,
  children,
}: {
  count: number;
  /** What is counted: "transaction". */
  noun: string;
  plural?: string;
  /** What the period comes to, said after the count: "7,250 spent". */
  more?: string | undefined;
  /** The month or cycle selector. */
  children: ReactNode;
}) {
  return (
    <div className={styles.line}>
      <span className={styles.summary} data-testid="summary">
        {count > 0 && (
          <>
            <b>{count}</b> {count === 1 ? noun : plural}
            {more && ` · ${more}`}
          </>
        )}
      </span>
      {children}
    </div>
  );
}
