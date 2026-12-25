// What the "+" asks first (2026-12-13, the owner's choice): Income, Transfer or Expense, each with the dot of its
// colour. Expense sits lowest, nearest the thumb. The Add screen opens the same sheet from its kind button to
// change kind; tapping the kind it already has offers every account there ("other").
import { Icon, type IconName } from "./Icon";
import styles from "./KindSheet.module.css";
import { Sheet } from "./Sheet";

export type EntryKind = "expense" | "income" | "transfer";

export const KIND_NAMES: Record<EntryKind, string> = { expense: "Expense", income: "Income", transfer: "Transfer" };

const ROWS: { kind: EntryKind; icon: IconName; line: string }[] = [
  { kind: "income", icon: "money-in", line: "Money coming in" },
  { kind: "transfer", icon: "between", line: "Money between your accounts" },
  { kind: "expense", icon: "money-out", line: "Money going out" },
];

/** The kind's mark, in its colour: on the + sheet, and small beside its name on the Add screen. */
export function KindDot({ kind, small = false }: { kind: EntryKind; small?: boolean }) {
  const row = ROWS.find((r) => r.kind === kind) ?? ROWS[2];
  return (
    <span className={small ? `${styles.dot} ${styles.small}` : styles.dot} data-kind={kind}>
      <Icon name={row?.icon ?? "money-out"} />
    </span>
  );
}

interface KindSheetProps {
  open: boolean;
  onClose: () => void;
  onPick: (kind: EntryKind) => void;
  /** The kind the entry has (the Add screen's kind button): marked, and tapping it again offers every account. */
  current?: string;
}

export function KindSheet({ open, onClose, onPick, current }: KindSheetProps) {
  return (
    <Sheet open={open} onClose={onClose} title="What are you adding?">
      <div className={styles.rows}>
        {ROWS.map((row) => (
          <button
            key={row.kind}
            type="button"
            className={styles.row}
            aria-label={KIND_NAMES[row.kind]}
            aria-pressed={current === undefined ? undefined : current === row.kind}
            onClick={() => {
              onPick(row.kind);
              onClose();
            }}
          >
            <KindDot kind={row.kind} />
            <span className={styles.text}>
              <b>{KIND_NAMES[row.kind]}</b>
              <span>{current === row.kind ? "Tap again to offer every account" : row.line}</span>
            </span>
          </button>
        ))}
      </div>
      {current === undefined && <p className={styles.tip}>Hold + to go straight to Expense</p>}
    </Sheet>
  );
}
