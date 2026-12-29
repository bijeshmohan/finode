// The top of an account's and an envelope's page: the figure straight on the page under the title, with the page's
// buttons beside it, then a quiet line or two and the months' bars. It has no card (the owner's choice, 2026-12-29;
// docs/developer/reference/ui-look.md, "The hero card"). What the figure is, is said by the line under it.
import { Fragment, type ReactNode } from "react";

import styles from "./PageHero.module.css";

export function PageHero({
  label,
  figure,
  below = false,
  buttons,
  children,
  testId,
}: {
  /** What the figure is, for screen readers. */
  label: string;
  figure: ReactNode;
  /** In red: less than there should be. */
  below?: boolean;
  buttons?: ReactNode;
  /** The lines that explain it, and the bars. */
  children: ReactNode;
  testId?: string;
}) {
  return (
    <section className={styles.hero} aria-label={label}>
      <div className={styles.top}>
        <p className={below ? `${styles.figure} ${styles.below}` : styles.figure} data-testid={testId}>
          {figure}
        </p>
        {buttons && <div className={styles.buttons}>{buttons}</div>}
      </div>
      {children}
    </section>
  );
}

/** One piece of a quiet line: "₹8,000 filled", the figure in ink; or only words ("Spent so far"). */
export interface Fact {
  figure?: string;
  words: string;
  /** The figure is money that came in: green. */
  came?: boolean;
  /** A bill due soon, or past its day. */
  tone?: "warn" | "over" | undefined;
}

/** "₹8,000 filled · ₹7,250 spent"; it breaks between two facts, not between a figure and its word. */
export function FactLine({ facts }: { facts: Fact[] }) {
  return (
    <p className={styles.facts}>
      {facts.map(({ figure, words, came, tone }, i) => (
        <Fragment key={words}>
          {i > 0 && " · "}
          {figure !== undefined && (
            <>
              <b className={came ? styles.came : undefined}>{figure}</b>
              {"\u00a0"}
            </>
          )}
          {tone ? <span className={styles[tone]}>{words}</span> : words}
        </Fragment>
      ))}
    </p>
  );
}
