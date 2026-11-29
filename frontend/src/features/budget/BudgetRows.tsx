// The rows of a budget: a category with what is left and one quiet line ("of 6,000.00 · 29% spent"), with no bar
// under them (option C of https://claude.ai/artifact/RNZteb9eYtF85nMECLVnyo, the owner's choice for now, 2026-11-29:
// a bar beside the icon tiles drew a second line under each row). How each reads is the server's
// (services/budget_view). A row opens the sheet where its amount is set.
import type { ReactNode } from "react";

import { useGrouping } from "../../app/currency";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { formatMoney } from "../../lib/money";
import styles from "./Budget.module.css";
import type { BudgetRow } from "./queries";

/** How much of the budget is spent, in words: "29% spent", or "nothing spent". */
function spentShare(percent: number): string {
  return percent > 0 ? `${String(percent)}% spent` : "nothing spent";
}

function Inside({ row }: { row: BudgetRow }) {
  const grouping = useGrouping();
  const negative = row.available.startsWith("-");
  return (
    <>
      <CategoryIconTile name={row.icon} />
      <span className={styles.main}>
        <span className={styles.name}>{row.name}</span>
        <span className={styles.sub}>
          {row.of !== null ? `of ${formatMoney(row.of, grouping)}` : "nothing assigned"}
          {row.state === "overspent" && (
            <>
              {" · "}
              <span className={styles.negative}>overspent</span>
            </>
          )}
          {row.state === "all_spent" && " · all spent"}
          {row.of !== null && row.state !== "overspent" && row.state !== "all_spent" && ` · ${spentShare(row.percent)}`}
          {row.hint && ` · ${row.hint}`}
        </span>
      </span>
      <span className={styles.amount}>
        <span className={negative ? styles.negative : undefined}>{formatMoney(row.available, grouping)}</span>
      </span>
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
