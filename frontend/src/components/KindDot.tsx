// The round mark of a kind of entry, in its own colour (2026-12-13, the owner's choice): at the top of an entry's page.
import { Icon, type IconName } from "./Icon";
import styles from "./KindDot.module.css";

export type EntryKind = "expense" | "income" | "transfer";

export const KIND_NAMES: Record<EntryKind, string> = { expense: "Expense", income: "Income", transfer: "Transfer" };

const ICONS: Record<EntryKind, IconName> = { expense: "money-out", income: "money-in", transfer: "between" };

export function KindDot({ kind }: { kind: EntryKind }) {
  return (
    <span className={styles.dot} data-kind={kind}>
      <Icon name={ICONS[kind]} />
    </span>
  );
}
