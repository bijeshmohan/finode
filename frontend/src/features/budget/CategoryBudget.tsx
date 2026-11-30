// A spending category's budget for a month, on the category's own page (where a Budgets row now leads; option A of
// https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx, the owner's choice, 2026-11-30): the card with what is left, the bar
// and what was spent of what there was; then the month's amount, Save, and Move money (which comes back here). How it
// reads is the server's (services/budget_view.reading); this only shows it.
import { useState } from "react";
import { Link, useLocation } from "react-router";

import { messageOf } from "../../api/messages";
import { useGrouping, usePlaces } from "../../app/currency";
import { useToast } from "../../app/toast";
import { AmountField } from "../../components/AmountField";
import { Figure } from "../../components/Figure";
import { Icon } from "../../components/Icon";
import look from "../../components/Page.module.css";
import { groupAmount, tidyAmount } from "../../lib/amount";
import { monthName } from "../../lib/dates";
import { formatMoney } from "../../lib/money";
import { sameAmount } from "../../lib/split";
import type { components } from "../../api/schema";
import styles from "./Budget.module.css";
import { useAssign } from "./queries";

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
          "Nothing assigned yet"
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

function AssignForm({ categoryId, month, budget }: { categoryId: string; month: string; budget: CategoryBudgetRead }) {
  const grouping = useGrouping();
  const places = usePlaces();
  const assign = useAssign();
  const toast = useToast();
  const here = useLocation();
  const [amount, setAmount] = useState(sameAmount(budget.assigned, "0") ? "" : groupAmount(budget.assigned, grouping));
  const back = encodeURIComponent(here.pathname + here.search);
  return (
    <form
      className={styles.assignForm}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const plain = amount.trim() ? tidyAmount(amount, places).replace(/,/g, "") : "0";
        assign.mutate(
          { id: categoryId, month, amount: plain },
          {
            onSuccess: () => {
              toast("Budget saved");
            },
          },
        );
      }}
    >
      <AmountField
        id={`assigned-${categoryId}`}
        label={`Assigned in ${monthName(month)}`}
        value={amount}
        onChange={setAmount}
        places={places}
        grouping={grouping}
      />
      {assign.isError && (
        <p className={styles.formError} role="alert">
          {messageOf(assign.error)}
        </p>
      )}
      <button type="submit" className={styles.save} disabled={assign.isPending} aria-busy={assign.isPending}>
        Save
      </button>
      <Link className={styles.moveLink} to={`/budget/move?month=${month}&source=${categoryId}&back=${back}`}>
        <Icon name="swap" />
        Move money
      </Link>
    </form>
  );
}

/** The card and the form; the form starts again from the server's amount when the month changes. */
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
      {/* Started again only for another month: keyed on the amount too, the form would be rebuilt when Save reads the
          new amount back, before its "Budget saved" came, and that message was lost. */}
      <AssignForm key={month} categoryId={categoryId} month={month} budget={budget} />
    </>
  );
}
