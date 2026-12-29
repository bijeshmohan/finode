// What is left to pay of a card's (or loan's) latest bill and when, in one line with Pay beside it, as on the phones
// (the owner's choice, 2026-12-29); or, without the days set, the way to set them.
import { Link } from "react-router";

import { FactLine } from "../../components/PageHero";
import { useCurrency, useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { shortDate } from "../../lib/dates";
import { formatMoney, withCurrency } from "../../lib/money";
import { positive } from "../../lib/split";
import styles from "./Accounts.module.css";
import type { AccountView } from "./queries";

export function CardBill({
  view,
  left = false,
}: {
  view: AccountView;
  /** On the bill's own cycle: "left to pay" of the statement shown. */
  left?: boolean;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  const { bill } = view;
  if (!bill || !positive(bill.bill)) return null;
  const over = bill.days_to_due < 0;
  const day = `${over ? "overdue since" : "due"} ${shortDate(bill.due_date, today)}`;
  return (
    <div className={styles.pay}>
      <FactLine
        facts={[
          {
            figure: withCurrency(formatMoney(bill.bill, grouping), code),
            words: left ? `left to pay, ${day}` : `bill ${day}`,
            tone: over ? "over" : view.bill_soon ? "warn" : undefined,
          },
        ]}
      />
      <Link
        className={styles.payButton}
        aria-label="Pay bill"
        to={`/transactions/new?pay=${view.id}&amount=${bill.bill}&back=/accounts/${view.id}`}
      >
        Pay
      </Link>
    </div>
  );
}

/** A card without its statement and due days: finode can't tell its bill until they are set. */
export function AddDays({ view }: { view: AccountView }) {
  if (!view.can_set_days) return null;
  return (
    <Link className={styles.addDays} to={`/accounts/${view.id}/edit`}>
      Add the bill days
    </Link>
  );
}
