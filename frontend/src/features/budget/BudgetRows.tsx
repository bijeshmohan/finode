// The rows of a budget: a category, what is left of it in words ("₹4,239 left", or "₹800 over" in red), and under
// that, quieter, what was spent of what there was ("1,761 of 6,000"), with the bar on the row's second line (2026-12-12,
// the owner's choice from the design audit: a row answers "how much can I still spend?"; it was "1,761 / 6,000", option
// A of https://claude.ai/artifact/JraLBXuJVmR6N8tw9SgiYj, 2026-11-30). A row with nothing to spend shows only what was
// spent. The bars part the rows, so Budgets draws no hairline between them. How each reads is the server's
// (services/budget_view: `available` is what is left, below zero when over). A row opens the category's page for the
// month, where its amount is set and money moved (and which comes back here).
import type { ReactNode } from "react";
import { Link } from "react-router";

import { useCurrency, useGrouping } from "../../app/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { formatMoney, withCurrency } from "../../lib/money";
import styles from "./Budget.module.css";
import type { BudgetRow } from "./queries";

function Inside({ row }: { row: BudgetRow }) {
  const grouping = useGrouping();
  const code = useCurrency();
  const money = (value: string) => formatMoney(value, grouping);
  if (row.of === null)
    return (
      <>
        <CategoryIconTile name={row.icon} tint={row.tint} />
        <span className={styles.name}>{row.name}</span>
        <span className={styles.spentOf}>
          <span className={styles.spent}>{money(row.activity)}</span>
        </span>
      </>
    );
  const short = row.available.startsWith("-");
  const left = withCurrency(money(short ? row.available.slice(1) : row.available), code);
  return (
    <>
      <CategoryIconTile name={row.icon} tint={row.tint} />
      <span className={styles.name}>{row.name}</span>
      <span className={short ? `${styles.left} ${styles.negative}` : styles.left}>
        {left} {short ? "over" : "left"}
      </span>
      <span className={row.over ? `${styles.bar} ${styles.over}` : styles.bar} aria-hidden="true">
        <i style={{ width: `${String(row.percent)}%` }} />
      </span>
      <span className={styles.of}>
        {money(row.activity)} of {money(row.of)}
      </span>
    </>
  );
}

export function BudgetRows({ rows, month }: { rows: BudgetRow[]; month: string }): ReactNode {
  const back = encodeURIComponent(`/budget?month=${month}`);
  return (
    <div className={styles.list} data-list-card="">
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
