// A spending category's envelope as it stood in a month, on the category's own page: the card with what is left, the
// bar and what was spent of what there was, then a link to the envelope's own page, where money is put in or moved
// (the month's amount and Save went with classic envelopes, 2026-12-19). How it reads is the server's
// (services/budget_view.reading); this only shows it.
import { Link } from "react-router";

import { useGrouping } from "../../app/currency";
import { Figure } from "../../components/Figure";
import { Icon } from "../../components/Icon";
import look from "../../components/Page.module.css";
import { monthName } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import type { components } from "../../api/schema";
import styles from "./Budget.module.css";

export type CategoryBudgetRead = components["schemas"]["CategoryBudgetRead"];

function Card({ budget, name }: { budget: CategoryBudgetRead; name: string }) {
  const grouping = useGrouping();
  return (
    <div className={look.heroCard}>
      <span className={styles.budgetLabel}>Left in {name}</span>
      <p className={budget.over ? `${look.heroBalance} ${styles.negative}` : look.heroBalance}>
        <Figure value={budget.available} />
      </p>
      {budget.of !== null && (
        <span className={budget.over ? `${styles.heroBar} ${styles.over}` : styles.heroBar} data-testid="budget-bar">
          <i style={{ width: `${String(budget.percent)}%` }} />
        </span>
      )}
      <p className={styles.budgetSpent} data-testid="budget-spent">
        {budget.of === null ? (
          "Nothing put in yet"
        ) : (
          <>
            <b className={budget.over ? styles.negative : undefined}>{formatMoney(budget.activity, grouping)}</b> spent
            of {formatMoney(budget.of, grouping)}
          </>
        )}
      </p>
    </div>
  );
}

/** The card, and the way to the envelope itself, where money is put in or moved (classic envelopes, 2026-12-19). */
export function CategoryBudget({
  categoryId,
  month,
  budget,
}: {
  categoryId: string;
  month: string;
  budget: CategoryBudgetRead;
}) {
  return (
    <>
      <Card budget={budget} name={monthName(month)} />
      <Link className={styles.moveLink} to={`/envelopes/${categoryId}`}>
        <Icon name="swap" />
        Fill or move money
      </Link>
    </>
  );
}
