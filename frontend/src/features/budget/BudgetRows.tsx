// The rows of a budget: a category and what was spent of what there was to spend ("1,761.00 / 6,000.00", the spent
// part in ink), with the bar on the row's second line; no words ("overspent", "all spent"): a row over its budget is
// red (option A of https://claude.ai/artifact/JraLBXuJVmR6N8tw9SgiYj, the owner's choice, 2026-11-30). The bars part the
// rows, so Budgets draws no hairline between them. How each reads is the server's (services/budget_view). A row opens
// the category's page for the month, where its amount is set and money moved (and which comes back here).
import type { ReactNode } from "react";
import { Link } from "react-router";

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

export function BudgetRows({ rows, month }: { rows: BudgetRow[]; month: string }): ReactNode {
  const back = encodeURIComponent(`/budget?month=${month}`);
  return (
    <div className={styles.list}>
      {rows.map((r) => (
        <Link
          key={r.category_id}
          className={`${styles.row} ${styles.withIcon}`}
          to={`/categories/${r.category_id}?month=${month}&back=${back}`}
        >
          <Inside row={r} />
        </Link>
      ))}
    </div>
  );
}
