// A card's hero, one billing cycle at a time (the owner's choice, 2026-11-29: option B of
// https://claude.ai/artifact/VKbdjzT6et5mrf7xavV4Nt). It follows the cycle chosen on the line under the name: this cycle is what was spent in it, with what is owed in all and the last
// bill to pay; a closed cycle is its statement, and the latest one what is left to pay of it. The figures are the
// server's (`AccountView.cycle`, `AccountView.bill`).
import type { ReactNode } from "react";
import { Link } from "react-router";

import { useCurrency, useGrouping } from "../../hooks/currency";
import { useToday } from "../../hooks/session";
import { Figure } from "../../components/Figure";
import { shortDate } from "../../lib/dates";
import { formatMoney, withCurrency } from "../../lib/money";
import { positive, sameAmount } from "../../lib/split";
import look from "../../components/Page.module.css";
import styles from "./Accounts.module.css";
import { dueText } from "./CardBill";
import type { AccountView } from "./queries";

type Cycle = NonNullable<AccountView["cycle"]>;
type Bill = NonNullable<AccountView["bill"]>;

export function CardCycle({
  view,
  cycle,
  children,
}: {
  view: AccountView;
  cycle: Cycle;
  /** The bills as bars, at the card's foot. */
  children?: ReactNode;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const today = useToday();
  const money = (value: string) => formatMoney(value, grouping);
  const day = (iso: string) => shortDate(iso, today);
  const bill = view.bill;
  const pay = bill && positive(bill.bill) && (
    <Link
      className={styles.billPay}
      to={`/transactions/new?pay=${view.id}&amount=${bill.bill}&back=/accounts/${view.id}`}
    >
      Pay bill
    </Link>
  );
  const dueClass = (b: Bill) => (b.days_to_due < 0 ? styles.over : view.bill_soon ? styles.warn : "");
  const label = cycle.current ? "Spent" : "Statement";
  return (
    <section className={look.heroCard} aria-label="Balance and bill">
      <div className={look.heroTop}>
        <span>{label}</span>
      </div>
      <p className={look.heroBalance}>
        <Figure value={cycle.current ? cycle.spent : (cycle.statement_balance ?? "0")} />
      </p>
      {cycle.current ? (
        <>
          <p className={styles.cycleNote}>
            Statement on {day(cycle.end)}
            {positive(view.balance) && ` · ${withCurrency(money(view.balance), code)} owed in all`}
          </p>
          {bill && positive(bill.bill) && (
            <div className={`${styles.bill} ${styles.billTop}`}>
              <div>
                <p className={styles.billLabel}>Last bill</p>
                <p className={styles.billFigure}>{withCurrency(money(bill.bill), code)}</p>
              </div>
              <p className={`${styles.billDue} ${dueClass(bill)}`.trim()}>
                {dueText(bill.days_to_due, bill.due_date, today)}
              </p>
            </div>
          )}
          {pay}
        </>
      ) : (
        <>
          <p className={styles.cycleNote}>
            Statement of {day(cycle.end)} · {money(cycle.spent)} spent, {money(cycle.paid)} paid
          </p>
          {cycle.latest_statement && bill ? (
            <div className={styles.bill}>
              <dl className={`${styles.billRows} ${styles.cycleRows}`}>
                {!sameAmount(bill.rounded_by, "0") && (
                  <div>
                    <dt>Rounded</dt>
                    <dd>
                      {positive(bill.rounded_by) ? "+" : "−"}
                      {money(bill.rounded_by.replace("-", ""))}
                    </dd>
                  </div>
                )}
                {positive(bill.paid_since) && (
                  <div>
                    <dt>Paid since</dt>
                    <dd>−{money(bill.paid_since)}</dd>
                  </div>
                )}
                <div className={styles.cycleLeft}>
                  <dt>Left to pay</dt>
                  <dd>{money(bill.bill)}</dd>
                </div>
              </dl>
              <p className={`${styles.billDue} ${styles.cycleDue} ${positive(bill.bill) ? dueClass(bill) : ""}`.trim()}>
                {positive(bill.bill) ? dueText(bill.days_to_due, bill.due_date, today) : "Paid"}
              </p>
              {pay}
            </div>
          ) : (
            cycle.due_date && <p className={styles.cycleNote}>Was due {day(cycle.due_date)}</p>
          )}
        </>
      )}
      {children}
    </section>
  );
}
