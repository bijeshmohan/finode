// The hero of an account that shows a month at a time (the owner's choice, 2026-11-29; the month itself sits on the line
// under the name since 2026-12-25): the balance at the month's end (today for this month), what it started at, and the
// money that came in and went out. What is owed (a loan) is signed "−", and says what was added and repaid. The figures
// are the server's (`AccountView.month`).
import type { ReactNode } from "react";

import { useCurrency, useGrouping } from "../../hooks/currency";
import { Figure } from "../../components/Figure";
import { formatMoney, signedMoney } from "../../lib/money";
import { positive } from "../../lib/split";
import look from "../../components/Page.module.css";
import { owedSign } from "./AccountRows";
import styles from "./Accounts.module.css";
import type { AccountView } from "./queries";

type Month = NonNullable<AccountView["month"]>;

export function AccountMonth({
  month,
  children,
}: {
  month: Month;
  /** What else the card says: how to see a card's bill, and the months as bars. */
  children?: ReactNode;
}) {
  const grouping = useGrouping();
  const code = useCurrency();
  const money = (value: string) => formatMoney(value, grouping);
  const came = positive(month.money_in) && !month.owed;
  return (
    <section className={look.heroCard} aria-label="Balance">
      <div className={look.heroTop}>
        <span>Balance</span>
      </div>
      <p className={look.heroBalance}>
        <Figure value={month.closing} sign={owedSign(month.closing, month.owed)} />
      </p>
      <p className={styles.cycleNote}>
        {month.current ? "Today" : "At the month's end"} · started at{" "}
        {signedMoney(month.opening, grouping, code, owedSign(month.opening, month.owed))}
      </p>
      <dl className={`${styles.billRows} ${styles.monthRows}`}>
        <div>
          <dt>{month.owed ? "Added" : "Money in"}</dt>
          {/* Green and "+" only for money that came in: a month with none reads a plain 0. */}
          <dd className={came ? styles.moneyIn : undefined}>
            {came ? "+" : ""}
            {money(month.money_in)}
          </dd>
        </div>
        <div>
          <dt>{month.owed ? "Repaid" : "Money out"}</dt>
          <dd>{money(month.money_out)}</dd>
        </div>
      </dl>
      {children}
    </section>
  );
}
