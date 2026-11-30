// The rows of a budget: a category and what was spent of what there was to spend ("1,761.00 / 6,000.00", the spent
// part in ink), with the bar on the row's second line; no words ("overspent", "all spent"): a row over its budget is
// red (option A of https://claude.ai/artifact/JraLBXuJVmR6N8tw9SgiYj, the owner's choice, 2026-11-30). The bars part the
// rows, so Budgets draws no hairline between them. How each reads is the server's (services/budget_view). A row opens
// the sheet where its amount is set.
import type { ReactNode } from "react";

import { useGrouping } from "../../app/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { formatMoney } from "../../lib/money";
import styles from "./Budget.module.css";
import type { BudgetRow } from "./queries";

function Inside({ row }: { row: BudgetRow }) {
  const grouping = useGrouping();
  return (
    <>
      <CategoryIconTile name={row.icon} />
      <span className={styles.name}>{row.name}</span>
      <span className={styles.spentOf}>
        <span className={row.over ? `${styles.spent} ${styles.negative}` : styles.spent}>
          {formatMoney(row.activity, grouping)}
        </span>
        {row.of !== null && <span className={styles.of}> / {formatMoney(row.of, grouping)}</span>}
      </span>
      {row.of !== null && (
        <span className={row.over ? `${styles.bar} ${styles.over}` : styles.bar} aria-hidden="true">
          <i style={{ width: `${String(row.percent)}%` }} />
        </span>
      )}
    </>
  );
}

export function BudgetRows({ rows, onOpen }: { rows: BudgetRow[]; onOpen: (row: BudgetRow) => void }): ReactNode {
  return (
    <div className={styles.list}>
      {rows.map((r) => (
        <button
          key={r.category_id}
          type="button"
          className={`${styles.row} ${styles.withIcon}`}
          onClick={() => {
            onOpen(r);
          }}
        >
          <Inside row={r} />
        </button>
      ))}
    </div>
  );
}
