// A selector that steps through periods: ‹ 2 Nov – 1 Dec ›, drawn like the month pill (plain text, no box), for periods
// a month picker cannot name, such as a card's billing cycles.
import { Icon } from "./Icon";
import styles from "./MonthPill.module.css";

interface StepPillProps {
  label: string;
  /** What the arrows step through, for their names: "cycle" gives "Previous cycle" and "Next cycle". */
  unit: string;
  /** Null when there is nothing that way: the arrow is greyed out. */
  onPrevious: (() => void) | null;
  onNext: (() => void) | null;
}

export function StepPill({ label, unit, onPrevious, onNext }: StepPillProps) {
  return (
    <span className={styles.pill}>
      <button
        type="button"
        className={styles.arrow}
        aria-label={`Previous ${unit}`}
        disabled={!onPrevious}
        onClick={() => {
          onPrevious?.();
        }}
      >
        <Icon name="back" />
      </button>
      <span className={styles.pick}>{label}</span>
      <button
        type="button"
        className={`${styles.arrow} ${styles.forward}`}
        aria-label={`Next ${unit}`}
        disabled={!onNext}
        onClick={() => {
          onNext?.();
        }}
      >
        <Icon name="back" />
      </button>
    </span>
  );
}
